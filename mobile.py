import json, webbrowser, webview, app
api = app.Api()
def init(host):
    webview.windows[0].host = host
    webbrowser.open = lambda url: host.open(url)
def call(name, args):
    try:
        if name.startswith("_"): raise ValueError(name)
        return json.dumps({"v": getattr(api, name)(*json.loads(args))})
    except Exception as e:
        return json.dumps({"e": str(e)})
