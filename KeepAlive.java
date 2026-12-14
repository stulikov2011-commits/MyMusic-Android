package com.mymusic.app;
import android.app.*;
import android.content.Intent;
import android.graphics.*;
import android.media.MediaMetadata;
import android.media.session.*;
import android.os.*;
import java.net.URL;

public class KeepAlive extends Service {
    static KeepAlive I;
    static MainActivity host;
    static String title = "MyMusic", artist = "", coverUrl = "";
    static Bitmap cover;
    static boolean playing, liked;
    static long pos, dur;
    MediaSession ms;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        I = this;
        ms = new MediaSession(this, "MyMusic");
        ms.setCallback(new MediaSession.Callback() {
            @Override public void onPlay() { send("play"); }
            @Override public void onPause() { send("pause"); }
            @Override public void onSkipToNext() { send("next"); }
            @Override public void onSkipToPrevious() { send("prev"); }
            @Override public void onSeekTo(long p) { send("seek:" + (p / 1000.0)); }
            @Override public void onCustomAction(String a, Bundle e) { if ("like".equals(a)) send("like"); }
        });
        ms.setActive(true);
        if (Build.VERSION.SDK_INT >= 26)
            getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel("play", "MyMusic", NotificationManager.IMPORTANCE_LOW));
    }

    static void send(String c) { if (host != null) host.eval("__media('" + c + "')"); }
    static void update() { if (I != null) I.refresh(); }

    static void setCover(final String url) {
        if (url.equals(coverUrl)) { update(); return; }
        coverUrl = url; cover = null; update();
        if (url.isEmpty()) return;
        new Thread(() -> {
            try {
                Bitmap b = BitmapFactory.decodeStream(new URL(url).openStream());
                if (url.equals(coverUrl)) { cover = b; update(); }
            } catch (Exception e) { }
        }).start();
    }

    @Override public int onStartCommand(Intent i, int f, int id) { refresh(); return START_NOT_STICKY; }
    @Override public void onDestroy() { ms.release(); I = null; super.onDestroy(); }

    void refresh() {
        long acts = PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE | PlaybackState.ACTION_PLAY_PAUSE
                | PlaybackState.ACTION_SKIP_TO_NEXT | PlaybackState.ACTION_SKIP_TO_PREVIOUS | PlaybackState.ACTION_SEEK_TO;
        ms.setPlaybackState(new PlaybackState.Builder().setActions(acts)
                .addCustomAction("like", "Нравится", liked ? R.drawable.ic_heart_on : R.drawable.ic_heart_off)
                .setState(playing ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED, pos, playing ? 1f : 0f).build());
        MediaMetadata.Builder md = new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, title)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, artist)
                .putLong(MediaMetadata.METADATA_KEY_DURATION, dur);
        if (cover != null) md.putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, cover);
        ms.setMetadata(md.build());
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "play") : new Notification.Builder(this);
        b.setSmallIcon(R.drawable.ic_note).setContentTitle(title).setContentText(artist)
                .setStyle(new Notification.MediaStyle().setMediaSession(ms.getSessionToken()));
        if (cover != null) b.setLargeIcon(cover);
        startForeground(1, b.build());
    }
}
