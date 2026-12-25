package io.github.fearless96.cyc;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Control your Company for Android.
 *
 * The game window (game/web) is shown in a WebView and the game engine
 * (game/cyc, Python) runs in Pyodide inside that page. All files are served
 * from https://appassets.androidplatform.net/: Pyodide from the APK, the game
 * from the APK or, after an update, from the app's own storage.
 *
 * Updates: the app compares its game version with game/VERSION on the main
 * branch of the GitHub repository. When that is newer it downloads the
 * repository archive and installs its game/ folder, exactly like the
 * computer version does. Saves are kept in the WebView's storage and are
 * never touched by an update.
 */
public class MainActivity extends Activity {
    static final String REPO = "Fearless96/Control-your-company";
    static final String VERSION_URL = "https://raw.githubusercontent.com/" + REPO + "/main/game/VERSION";
    static final String APP_URL = "https://raw.githubusercontent.com/" + REPO + "/main/android/app.json";
    static final String ARCHIVE_URL = "https://codeload.github.com/" + REPO + "/zip/refs/heads/main";
    static final String RELEASES_URL = "https://github.com/" + REPO + "/releases/latest";
    static final String HOST = "appassets.androidplatform.net";

    WebView web;
    SharedPreferences prefs;
    volatile File gameRoot;      // downloaded game, or null to use the one in the APK
    String bundled;              // game version inside the APK
    volatile String remoteVersion;
    volatile JSONObject apkUpdate;
    final Net net = new Net();
    android.net.wifi.WifiManager.MulticastLock multicast;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        prefs = getSharedPreferences("cyc", MODE_PRIVATE);
        bundled = readAll(asset("game/VERSION")).trim();
        File dl = new File(getFilesDir(), "game");
        File v = new File(dl, "VERSION");
        if (v.isFile() && cmp(readFile(v), bundled) > 0) gameRoot = dl;

        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setTextZoom(100);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (!HOST.equals(u.getHost())) return null;
                return serve(u.getPath());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (HOST.equals(u.getHost())) return false;
                openUrl(u.toString());
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(), "AndroidApp");
        if (state != null) web.restoreState(state);
        else web.loadUrl("https://" + HOST + "/game/web/index.html?app=android");

        new Thread(this::backgroundCheck).start();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) web.evaluateJavascript("window.CYC_BRIDGE && CYC_BRIDGE.saveNow && CYC_BRIDGE.saveNow()", null);
    }

    @Override
    protected void onDestroy() {
        net.hostStop();
        net.close();
        if (multicast != null && multicast.isHeld()) multicast.release();
        super.onDestroy();
    }

    /** While this phone hosts a game: keep the screen on and hear "find games" requests. */
    void hosting(boolean on) {
        runOnUiThread(() -> {
            if (on) getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
        try {
            if (multicast == null) {
                android.net.wifi.WifiManager w = (android.net.wifi.WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
                multicast = w.createMulticastLock("cyc-discovery");
                multicast.setReferenceCounted(false);
            }
            if (on) multicast.acquire(); else if (multicast.isHeld()) multicast.release();
        } catch (Exception e) { /* discovery is optional */ }
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(function(){var m=document.querySelector('#modal-root .modal, #modal-root > *');"
                + "if(m){m.remove();return 'm'} if(location.hash && location.hash!=='#/'){history.back();return 'b'} return ''})()",
                (r) -> { if (r == null || r.equals("\"\"")) moveTaskToBack(true); });
    }

    // ------------------------------------------------------------ file server
    WebResourceResponse serve(String path) {
        try {
            if (path == null) path = "/";
            if (path.contains("..")) return notFound();
            InputStream in = null;
            if (path.equals("/game/files.json")) {
                in = new ByteArrayInputStream(gameFiles().getBytes("UTF-8"));
            } else if (path.startsWith("/game/")) {
                String rel = path.substring(6);
                File root = gameRoot;
                if (root != null) {
                    File f = new File(root, rel);
                    if (f.isFile()) in = new FileInputStream(f);
                } else {
                    in = asset("game/" + rel);
                }
            } else if (path.startsWith("/pyodide/")) {
                in = asset(path.substring(1));
            }
            if (in == null) return notFound();
            Map<String, String> h = new HashMap<>();
            h.put("Cache-Control", "no-cache");
            h.put("Access-Control-Allow-Origin", "*");
            return new WebResourceResponse(mime(path), mime(path).startsWith("text") || path.endsWith(".js") || path.endsWith(".json") ? "utf-8" : null, 200, "OK", h, in);
        } catch (IOException e) {
            return notFound();
        }
    }

    WebResourceResponse notFound() {
        return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", new HashMap<>(), new ByteArrayInputStream(new byte[0]));
    }

    static String mime(String p) {
        if (p.endsWith(".html")) return "text/html";
        if (p.endsWith(".css")) return "text/css";
        if (p.endsWith(".js") || p.endsWith(".mjs")) return "text/javascript";
        if (p.endsWith(".json")) return "application/json";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".wasm")) return "application/wasm";
        if (p.endsWith(".zip")) return "application/zip";
        if (p.endsWith(".py") || p.endsWith("VERSION")) return "text/plain";
        return "application/octet-stream";
    }

    /** The files Pyodide needs: VERSION and the Python package. */
    String gameFiles() throws IOException {
        JSONArray a = new JSONArray();
        a.put("VERSION");
        File root = gameRoot;
        String[] names = root != null ? new File(root, "cyc").list() : getAssets().list("game/cyc");
        if (names != null) for (String n : names) if (n.endsWith(".py")) a.put("cyc/" + n);
        return a.toString();
    }

    InputStream asset(String name) {
        try { return getAssets().open(name); } catch (IOException e) { return null; }
    }

    // ------------------------------------------------------------ updates
    String currentVersion() {
        File root = gameRoot;
        return root != null ? readFile(new File(root, "VERSION")).trim() : bundled;
    }

    static int cmp(String a, String b) {
        String[] x = a.trim().split("\\."), y = b.trim().split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? num(x[i]) : 0, q = i < y.length ? num(y[i]) : 0;
            if (p != q) return p < q ? -1 : 1;
        }
        return 0;
    }

    static int num(String s) {
        try { return Integer.parseInt(s.trim()); } catch (NumberFormatException e) { return 0; }
    }

    String check() {
        try {
            remoteVersion = new String(download(VERSION_URL + "?t=" + System.currentTimeMillis(), 8000), "UTF-8").trim();
            return remoteVersion;
        } catch (Exception e) {
            return null;
        }
    }

    /** Download the repository and install its game/ folder. Returns the new version. */
    synchronized String install() throws Exception {
        byte[] zip = download(ARCHIVE_URL, 120000);
        File base = getFilesDir();
        File fresh = new File(base, "game_new"), old = new File(base, "game_old"), cur = new File(base, "game");
        deleteTree(fresh);
        int files = 0;
        try (ZipInputStream z = new ZipInputStream(new ByteArrayInputStream(zip))) {
            ZipEntry e;
            byte[] buf = new byte[65536];
            while ((e = z.getNextEntry()) != null) {
                String n = e.getName();
                int slash = n.indexOf('/');
                if (slash < 0) continue;
                n = n.substring(slash + 1);
                if (!n.startsWith("game/") || e.isDirectory() || n.contains("..") || n.contains("__pycache__")) continue;
                File out = new File(fresh, n.substring(5));
                out.getParentFile().mkdirs();
                try (OutputStream o = new FileOutputStream(out)) {
                    int r;
                    while ((r = z.read(buf)) > 0) o.write(buf, 0, r);
                }
                files++;
            }
        }
        File ver = new File(fresh, "VERSION");
        if (files == 0 || !ver.isFile() || !new File(fresh, "cyc/mobile.py").isFile() || !new File(fresh, "web/mobile.js").isFile())
            throw new IOException("The download did not contain an Android-ready game.");
        String v = readFile(ver).trim();
        deleteTree(old);
        if (cur.exists() && !cur.renameTo(old)) throw new IOException("Could not replace the game files.");
        if (!fresh.renameTo(cur)) { old.renameTo(cur); throw new IOException("Could not install the game files."); }
        deleteTree(old);
        gameRoot = cur;
        return v;
    }

    void backgroundCheck() {
        String r = check();
        if (r != null && cmp(r, currentVersion()) > 0 && prefs.getBoolean("auto_update", true)) {
            try {
                final String v = install();
                runOnUiThread(() -> web.evaluateJavascript("window.cycUpdated && cycUpdated(" + JSONObject.quote(v) + ")", null));
            } catch (Exception e) { /* try again next start */ }
        }
        // the app itself (only needed when the Android wrapper changes)
        try {
            JSONObject j = new JSONObject(new String(download(APP_URL, 8000), "UTF-8"));
            JSONObject mine = new JSONObject(readAll(asset("app.json")));
            if (j.optInt("apk", 0) > mine.optInt("apk", 0)) {
                JSONObject info = new JSONObject();
                info.put("versionName", j.optString("versionName", "new"));
                info.put("url", RELEASES_URL);
                apkUpdate = info;
                runOnUiThread(() -> web.evaluateJavascript("window.cycApkUpdate && cycApkUpdate(" + info + ")", null));
            }
        } catch (Exception e) { /* offline */ }
    }

    static byte[] download(String url, int timeout) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(timeout);
        c.setReadTimeout(timeout);
        c.setRequestProperty("User-Agent", "ControlYourCompany-android");
        c.setRequestProperty("Cache-Control", "no-cache");
        try {
            if (c.getResponseCode() != 200) throw new IOException("HTTP " + c.getResponseCode());
            try (InputStream in = new BufferedInputStream(c.getInputStream())) { return readBytes(in); }
        } finally {
            c.disconnect();
        }
    }

    // ------------------------------------------------------------ helpers
    static byte[] readBytes(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        int r;
        while ((r = in.read(buf)) > 0) b.write(buf, 0, r);
        return b.toByteArray();
    }

    static String readAll(InputStream in) {
        if (in == null) return "";
        try (InputStream i = in) { return new String(readBytes(i), "UTF-8"); } catch (IOException e) { return ""; }
    }

    static String readFile(File f) {
        try { return readAll(new FileInputStream(f)); } catch (IOException e) { return ""; }
    }

    static void deleteTree(File f) {
        if (f == null || !f.exists()) return;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteTree(k);
        f.delete();
    }

    void openUrl(String url) {
        try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception e) { /* no browser */ }
    }

    /** Called from the page (mobile.js) as window.AndroidApp. */
    class Bridge {
        @JavascriptInterface
        public String checkUpdate() {
            try {
                String r = check();
                JSONObject o = new JSONObject();
                o.put("remote", r == null ? JSONObject.NULL : r);
                o.put("newer", r != null && cmp(r, currentVersion()) > 0);
                return o.toString();
            } catch (Exception e) { return "{\"remote\":null,\"newer\":false}"; }
        }

        @JavascriptInterface
        public String installUpdate() {
            try {
                JSONObject o = new JSONObject();
                o.put("ok", true);
                o.put("version", install());
                return o.toString();
            } catch (Exception e) {
                return "{\"ok\":false,\"error\":" + JSONObject.quote("The update failed: " + e.getMessage()) + "}";
            }
        }

        /** What the start screen shows: a newer game version, if one was found. */
        @JavascriptInterface
        public String updateInfo() {
            try {
                String r = remoteVersion;
                if (r == null) return "null";
                JSONObject o = new JSONObject();
                o.put("remote", r);
                o.put("newer", cmp(r, currentVersion()) > 0);
                return o.toString();
            } catch (Exception e) { return "null"; }
        }

        @JavascriptInterface
        public void setAutoUpdate(boolean on) { prefs.edit().putBoolean("auto_update", on).apply(); }

        @JavascriptInterface
        public void openUrl(String url) {
            if (url != null && (url.startsWith("https://") || url.startsWith("http://"))) MainActivity.this.openUrl(url);
        }

        // ---- multiplayer (see Net.java and game/cyc/mobile.py)
        @JavascriptInterface
        public String localIp() { return Net.localIp(); }

        @JavascriptInterface
        public String netConnect(String host, int port, String hello) { return net.connect(host, port, hello); }

        @JavascriptInterface
        public String netSend(String line) { return net.send(line); }

        @JavascriptInterface
        public String netRecv(int timeoutMs) { return net.recv(Math.min(Math.max(timeoutMs, 0), 30000)); }

        @JavascriptInterface
        public void netClose() { net.close(); }

        @JavascriptInterface
        public String netDiscover(int timeoutMs) {
            hosting(net.hosting());     // makes sure the multicast lock exists
            try {
                if (multicast != null) multicast.acquire();
                return net.discover(Math.min(Math.max(timeoutMs, 200), 5000));
            } finally {
                if (multicast != null && !net.hosting()) multicast.release();
            }
        }

        @JavascriptInterface
        public String hostStart(int port) {
            String err = net.hostStart(port);
            if (err.isEmpty()) hosting(true);
            return err;
        }

        @JavascriptInterface
        public String hostPoll() { return net.hostPoll(); }

        @JavascriptInterface
        public void hostSend(int id, String line) { net.hostSend(id, line); }

        @JavascriptInterface
        public void hostClose(int id) { net.hostClose(id); }

        @JavascriptInterface
        public void hostInfo(String json) { net.hostInfo(json); }

        @JavascriptInterface
        public void hostStop() {
            net.hostStop();
            hosting(false);
        }

        @JavascriptInterface
        public void quit() { runOnUiThread(MainActivity.this::finishAndRemoveTask); }
    }
}
