package com.elifapartmani;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.JavascriptInterface;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

/** Sayfanın çağırdığı köprünün ekrana ihtiyaç duymayan kısmı: hem açık uygulama hem arka plan eşitlemesi kullanır. */
abstract class Kopru {
    /** Uygulama yalnız bu adreslerle konuşur. */
    private static final List<String> SUNUCULAR = Arrays.asList(
            "firestore.googleapis.com", "identitytoolkit.googleapis.com", "securetoken.googleapis.com");

    private final Context c;

    Kopru(Context c) {
        this.c = c;
    }

    /** Sayfada kod çalıştırır. */
    abstract void js(String kod);

    private SharedPreferences ayar() {
        return c.getSharedPreferences("uygulama", Context.MODE_PRIVATE);
    }

    @JavascriptInterface
    public String load() {
        String s = Storage.veriOku(c), o = oturumOku();
        // Giriş bilgisi ayrı dosyada; sayfaya kayıtlarla birlikte verilir
        if (!o.isEmpty() && s.startsWith("{") && !s.contains("\"_oturum\":"))
            s = "{\"_oturum\":" + o + (s.trim().length() > 2 ? "," : "") + s.substring(1);
        return s;
    }

    @JavascriptInterface
    public boolean save(String json) {
        return Storage.veriYaz(c, json);
    }

    /** Kayıt dosyası bozuk çıktıysa açılan kopya: "onceki" ya da yedek dosyasının adı. */
    @JavascriptInterface
    public String kurtarilan() {
        return Storage.kurtarilan;
    }

    /** Giriş bilgisi kayıtlardan ayrı durur; telefonun bulut yedeğine girmez. */
    @JavascriptInterface
    public String oturumOku() {
        return Storage.read(c, "oturum.json");
    }

    @JavascriptInterface
    public boolean oturumYaz(String json) {
        if (json == null || json.isEmpty()) {
            new File(c.getFilesDir(), "oturum.json").delete();
            return true;
        }
        return Storage.write(c, "oturum.json", json);
    }

    @JavascriptInterface
    public void setReminders(String json) {
        Storage.write(c, "reminders.json", json);
        Reminders.scheduleDaily(c);
    }

    /** Son başarılı eşitleme: eski bilgiyle çıkan bildirimde tarihi yazılır. */
    @JavascriptInterface
    public void senkZamani(boolean acik) {
        ayar().edit().putLong("senk_son", acik ? System.currentTimeMillis() : 0).apply();
    }

    @JavascriptInterface
    public String notificationLog() {
        String s = Storage.read(c, "bildirim_log.json");
        return s.isEmpty() ? "[]" : s;
    }

    @JavascriptInterface
    public void setWidget(String json) {
        ayar().edit().putString("widget", json).apply();
        ElifWidget.guncelle(c);
    }

    @JavascriptInterface
    public String versionName() {
        return BuildConfig.VERSION_NAME;
    }

    @JavascriptInterface
    public int versionCode() {
        return BuildConfig.VERSION_CODE;
    }

    @JavascriptInterface
    public int nativeApi() {
        return BuildConfig.NATIVE_API;
    }

    @JavascriptInterface
    public int webVersion() {
        return Updater.currentWeb(c);
    }

    @JavascriptInterface
    public boolean getLock() {
        return ayar().getBoolean("kilit", false);
    }

    @JavascriptInterface
    public boolean fotoKaydet(String ad, String base64) {
        File f = foto(ad);
        if (f == null) return false;
        try {
            f.getParentFile().mkdirs();
            byte[] b = android.util.Base64.decode(base64, android.util.Base64.DEFAULT);
            File tmp = new File(f.getPath() + ".tmp");
            try (OutputStream os = new FileOutputStream(tmp)) {
                os.write(b);
            } catch (Exception e) {
                tmp.delete();
                return false;
            }
            return tmp.renameTo(f);
        } catch (Exception e) {
            return false;
        }
    }

    @JavascriptInterface
    public String fotoOku(String ad) {
        File f = foto(ad);
        if (f == null || !f.exists() || f.length() > 8 * 1024 * 1024) return "";
        try (InputStream in = new FileInputStream(f)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream((int) f.length());
            Storage.aktar(in, o);
            return android.util.Base64.encodeToString(o.toByteArray(), android.util.Base64.NO_WRAP);
        } catch (Exception e) {
            return "";
        }
    }

    /** Fotoğraflar telefonun uygulama klasöründe saklanır (files/foto) */
    @JavascriptInterface
    public String fotoKlasor() {
        return "file://" + new File(c.getFilesDir(), "foto").getAbsolutePath() + "/";
    }

    @JavascriptInterface
    public boolean fotoVar(String ad) {
        File f = foto(ad);
        return f != null && f.exists();
    }

    @JavascriptInterface
    public void fotoSil(String ad) {
        File f = foto(ad);
        if (f != null) f.delete();
    }

    private File foto(String ad) {
        if (ad == null || ad.isEmpty() || ad.contains("/") || ad.contains("..")) return null;
        return new File(new File(c.getFilesDir(), "foto"), ad);
    }

    /** Eşitleme için HTTP isteği (sayfa yerine telefon yapar, CORS sorunu olmaz). */
    @JavascriptInterface
    public void http(String id, String method, String url, String body, String headersJson) {
        new Thread(() -> {
            int code = 0;
            String resp = "";
            HttpURLConnection h = null;
            try {
                URL u = new URL(url);
                if (!"https".equals(u.getProtocol()) || !SUNUCULAR.contains(u.getHost())) throw new Exception("İzin verilmeyen adres");
                h = (HttpURLConnection) u.openConnection();
                h.setConnectTimeout(15000);
                h.setReadTimeout(30000);
                h.setInstanceFollowRedirects(false);
                h.setRequestMethod(method);
                JSONObject b = new JSONObject(headersJson == null || headersJson.isEmpty() ? "{}" : headersJson);
                java.util.Iterator<String> it = b.keys();
                while (it.hasNext()) {
                    String k = it.next();
                    h.setRequestProperty(k, b.getString(k));
                }
                if (body != null && !body.isEmpty()) {
                    h.setDoOutput(true);
                    try (OutputStream os = h.getOutputStream()) {
                        os.write(body.getBytes(StandardCharsets.UTF_8));
                    }
                }
                code = h.getResponseCode();
                InputStream is = code >= 400 ? h.getErrorStream() : h.getInputStream();
                if (is != null) try (InputStream in = is) {
                    resp = MainActivity.readAll(in);
                }
            } catch (Exception e) {
                code = 0;
                resp = String.valueOf(e.getMessage());
            } finally {
                if (h != null) h.disconnect();
            }
            js("window.onHttp && window.onHttp(" + JSONObject.quote(id) + "," + code + "," + JSONObject.quote(resp) + ")");
        }).start();
    }
}
