package com.mymusic.app;
import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.*;
import android.view.WindowManager;
import android.webkit.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    private WebView web;
    private PyObject py;
    private final ExecutorService pool = Executors.newCachedThreadPool();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
        py = Python.getInstance().getModule("mobile");
        py.callAttr("init", this);
        KeepAlive.host = this;
        web = new WebView(this);
        web.setBackgroundColor(0xFF000000);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setMediaPlaybackRequiresUserGesture(false);
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new Bridge(), "Native");
        setContentView(web);
        WindowManager.LayoutParams lp = getWindow().getAttributes(); lp.preferredRefreshRate = 120f; getWindow().setAttributes(lp);
        try (InputStream in = getAssets().open("ui.html")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
            web.loadDataWithBaseURL("https://mymusic.local/", new String(out.toByteArray(), StandardCharsets.UTF_8), "text/html", "utf-8", null);
        } catch (IOException e) { throw new RuntimeException(e); }
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        Intent keep = new Intent(this, KeepAlive.class);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(keep); else startService(keep);
    }
    public void eval(String js) { runOnUiThread(() -> web.evaluateJavascript(js, null)); }
    public void open(String url) { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); }
    @Override protected void onResume() { super.onResume(); KeepAlive.host = this; if (web != null) web.onResume(); }
    @Override public void onBackPressed() { moveTaskToBack(true); }
    @Override protected void onDestroy() { stopService(new Intent(this, KeepAlive.class)); super.onDestroy(); }

    class Bridge {
        @JavascriptInterface public void media(String t, String a, String c, double d) {
            KeepAlive.title = t; KeepAlive.artist = a; KeepAlive.dur = (long) d; KeepAlive.pos = 0; KeepAlive.setCover(c);
        }
        @JavascriptInterface public void playstate(boolean p, double pos, boolean l) {
            KeepAlive.playing = p; KeepAlive.pos = (long) pos; KeepAlive.liked = l; KeepAlive.update();
        }
        @JavascriptInterface public void call(int id, String name, String args) {
            pool.execute(() -> eval("__done(" + id + "," + py.callAttr("call", name, args).toString() + ")"));
        }
    }
}
