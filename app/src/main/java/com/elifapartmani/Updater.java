package com.elifapartmani;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.os.Build;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * İki katmanlı güncelleme:
 *  1) Ekran güncellemesi: index.html, app.js, app.css GitHub sürümünden indirilir ve
 *     bir sonraki açılışta (ya da "Yenile" ile) kullanılır. APK kurmaya gerek yok.
 *  2) Uygulama (APK) güncellemesi: sadece Android tarafı değiştiğinde gerekir; uygulama
 *     içinden indirilir ve sistem kurulum ekranı açılır.
 */
final class Updater {
    private Updater() {}

    /** Dosyalar doğrudan sürüm sayfasından alınır; GitHub API'sinin saatlik sınırına takılmaz. */
    private static final String SURUMLER = "https://github.com/umutyasa/elif-apartmani/releases";
    /** Açılıp "çalışıyorum" demeyen ekran sürümü bu kadar açılıştan sonra bırakılır. */
    private static final int DENEME_SINIRI = 2;
    private static final String[] WEB_FILES = {"index.html", "app.js", "app.css", "senk.js"};

    static SharedPreferences sp(Context c) {
        return c.getSharedPreferences("guncelleme", Context.MODE_PRIVATE);
    }

    static File webDir(Context c) {
        return new File(c.getFilesDir(), "web");
    }

    /** APK içine gömülü ekranların sürümü. */
    static int bundledWeb(Context c) {
        try (InputStream is = c.getAssets().open("web.json")) {
            return new JSONObject(MainActivity.readAll(is)).optInt("surum", 0);
        } catch (Exception e) {
            return 0;
        }
    }

    static int currentWeb(Context c) {
        int indirilen = sp(c).getInt("web_surum", 0);
        boolean var = new File(webDir(c), "index.html").exists();
        return Math.max(bundledWeb(c), var ? indirilen : 0);
    }

    /** Açılışta yüklenecek adres: indirilen ekranlar APK'dakilerden yeniyse onlar. */
    static String startUrl(Context c) {
        File idx = new File(webDir(c), "index.html");
        int indirilen = sp(c).getInt("web_surum", 0);
        if (idx.exists() && indirilen > bundledWeb(c)) return "file://" + idx.getAbsolutePath();
        return "file:///android_asset/index.html";
    }

    /** Uygulama her açılışta çağırır: yeni ekran sürümü üst üste açılamadıysa öncekine döner. */
    static void acilisBasla(Context c) {
        SharedPreferences p = sp(c);
        if (!onayBekliyor(c)) return;
        int n = p.getInt("deneme", 0);
        if (n >= DENEME_SINIRI) geriAl(c);
        else p.edit().putInt("deneme", n + 1).commit();
    }

    /** İndirilen sürüm kullanılıyor, kendini bildirebilen türden ve henüz bildirmedi. */
    static boolean onayBekliyor(Context c) {
        SharedPreferences p = sp(c);
        return startUrl(c).startsWith("file:///data") && p.getBoolean("bildirir", false) && p.getInt("onay", 0) != p.getInt("web_surum", 0);
    }

    /** Sayfa sorunsuz açıldı. */
    static void acildi(Context c) {
        SharedPreferences p = sp(c);
        if (p.getInt("onay", 0) != p.getInt("web_surum", 0) || p.getInt("deneme", 0) != 0)
            p.edit().putInt("onay", p.getInt("web_surum", 0)).putInt("deneme", 0).apply();
    }

    /** Açılmayan sürüm bırakılır: önce bir önceki indirilen, o da yoksa APK içindeki ekranlar. */
    static synchronized void geriAl(Context c) {
        SharedPreferences p = sp(c);
        int kotu = p.getInt("web_surum", 0), onceki = p.getInt("onceki_surum", 0);
        File dir = webDir(c), eski = new File(c.getFilesDir(), "web_onceki");
        Storage.sil(dir);
        boolean dondu = onceki > 0 && new File(eski, "index.html").exists() && eski.renameTo(dir);
        p.edit().putInt("kotu", kotu).putInt("web_surum", dondu ? onceki : 0).putInt("onay", dondu ? onceki : 0)
                .putInt("onceki_surum", 0).putInt("deneme", 0).putInt("geri_donulen", kotu).commit();
        android.util.Log.w("Elif", "ekran " + kotu + " açılmadı, dönülen: " + currentWeb(c));
    }

    static boolean denemeKanali(Context c) {
        return sp(c).getBoolean("deneme_kanali", false);
    }

    private static String get(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(20000);
        c.setInstanceFollowRedirects(true);
        try {
            int code = c.getResponseCode();
            if (code == 429 || code == 403) throw new Exception("sinir");
            if (code != 200) throw new Exception("HTTP " + code);
            try (InputStream is = c.getInputStream()) {
                return MainActivity.readAll(is);
            }
        } finally {
            c.disconnect();
        }
    }

    /**
     * Sürümü kontrol eder, gerekiyorsa ekranları indirir.
     * Dönen JSON: {durum: "guncel"|"ekran"|"apk"|"hata", surum, notlar, apkUrl}
     */
    static JSONObject check(Context c) {
        synchronized (KONTROL) {
            return kontrolEt(c);
        }
    }

    /** Aynı anda tek kontrol yapılır; indirme sürerken ekran beklemez, yalnız dosyalar yer değiştirirken kilitlenir. */
    private static final Object KONTROL = new Object();

    private static JSONObject kontrolEt(Context c) {
        JSONObject out = new JSONObject();
        try {
            JSONObject w = new JSONObject(get(SURUMLER + "/latest/download/web.json"));
            String kok = SURUMLER + "/download/v" + w.optInt("surum", 0) + "/";
            if (denemeKanali(c)) {
                try {
                    JSONObject d = new JSONObject(get(SURUMLER + "/download/deneme/web.json"));
                    if (d.optInt("surum", 0) > w.optInt("surum", 0)) {
                        w = d;
                        kok = SURUMLER + "/download/deneme/";
                    }
                } catch (Exception ignored) {
                }
            }
            int surum = w.optInt("surum", 0), gerekli = w.optInt("native", 1);
            out.put("surum", surum);
            out.put("notlar", w.optString("not", ""));
            out.put("apkUrl", kok + "ElifApartmani.apk");
            if (gerekli > BuildConfig.NATIVE_API) {
                out.put("durum", "apk");
                return out;
            }
            if (surum == sp(c).getInt("kotu", 0)) {
                out.put("durum", "guncel");
                return out;
            }
            if (surum <= currentWeb(c)) {
                out.put("durum", "guncel");
                return out;
            }
            // Ekranları indir: önce geçici klasöre, hepsi inince yer değiştir
            File tmp = new File(c.getFilesDir(), "web_yeni");
            Storage.sil(tmp);
            tmp.mkdirs();
            JSONObject ozet = w.optJSONObject("ozet");
            java.util.Set<String> dosyalar = new java.util.LinkedHashSet<>(java.util.Arrays.asList(WEB_FILES));
            if (ozet != null) {
                java.util.Iterator<String> it = ozet.keys();
                while (it.hasNext()) {
                    String f = it.next();
                    if (f.matches("[A-Za-z0-9_-]+\\.(js|css|html)")) dosyalar.add(f);
                }
            }
            for (String f : dosyalar) {
                String body = get(kok + f);
                if (body.length() < 200) throw new Exception(f + " eksik");
                byte[] b = body.getBytes(StandardCharsets.UTF_8);
                if (ozet != null && ozet.has(f) && !ozet.getString(f).equalsIgnoreCase(sha256(b))) throw new Exception(f + " bozuk indi");
                try (OutputStream os = new FileOutputStream(new File(tmp, f))) {
                    os.write(b);
                }
            }
            String idx = readFile(new File(tmp, "index.html"));
            if (!idx.contains("app.js") || !idx.contains("main")) throw new Exception("index.html geçersiz");
            boolean bildirir = readFile(new File(tmp, "app.js")).contains("BR.acildi(");
            yerlestir(c, tmp, surum, bildirir);
            out.put("durum", "ekran");
        } catch (Exception e) {
            try {
                out.put("durum", "hata");
                out.put("hata", String.valueOf(e.getMessage()));
            } catch (Exception ignored) {
            }
        }
        return out;
    }

    private static String readFile(File f) throws Exception {
        try (InputStream is = new FileInputStream(f)) {
            return MainActivity.readAll(is);
        }
    }

    private static synchronized void yerlestir(Context c, File tmp, int surum, boolean bildirir) throws Exception {
        File dir = webDir(c), eski = new File(c.getFilesDir(), "web_onceki");
        SharedPreferences p = sp(c);
        int simdiki = p.getInt("web_surum", 0);
        // Çalıştığı bilinen sürüm saklanır; yenisi açılmazsa ona dönülür
        boolean sakla = dir.exists() && simdiki > 0 && !onayBekliyor(c);
        if (sakla) {
            Storage.sil(eski);
            if (!dir.renameTo(eski)) throw new Exception("taşınamadı");
        } else {
            Storage.sil(dir);
        }
        if (!tmp.renameTo(dir)) {
            if (sakla) eski.renameTo(dir);
            throw new Exception("taşınamadı");
        }
        SharedPreferences.Editor e = p.edit().putInt("web_surum", surum).putBoolean("bildirir", bildirir).putInt("deneme", 0);
        if (sakla) e.putInt("onceki_surum", simdiki);
        e.commit();
    }

    private static String sha256(byte[] b) throws Exception {
        StringBuilder s = new StringBuilder();
        for (byte x : java.security.MessageDigest.getInstance("SHA-256").digest(b)) s.append(String.format(java.util.Locale.US, "%02x", x));
        return s.toString();
    }

    interface Progress {
        void on(int yuzde);
    }

    /** APK'yı indirir ve sistemin kurulum onay ekranını açar. */
    static void installApk(Context c, String url, Progress p) throws Exception {
        HttpURLConnection con = (HttpURLConnection) new URL(url).openConnection();
        con.setConnectTimeout(15000);
        con.setReadTimeout(30000);
        con.setInstanceFollowRedirects(true);
        int code = con.getResponseCode();
        if (code != 200) throw new Exception("İndirilemedi (" + code + ")");
        long toplam = con.getContentLengthLong();
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(c.getPackageName());
        int sid = pi.createSession(params);
        try (PackageInstaller.Session s = pi.openSession(sid);
             InputStream in = con.getInputStream()) {
            OutputStream out = s.openWrite("ElifApartmani.apk", 0, toplam > 0 ? toplam : -1);
            byte[] buf = new byte[64 * 1024];
            long okunan = 0;
            int n, son = -1;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                okunan += n;
                if (toplam > 0) {
                    int y = (int) (okunan * 100 / toplam);
                    if (y != son) {
                        son = y;
                        p.on(y);
                    }
                }
            }
            s.fsync(out);
            out.close();
            Intent i = new Intent(c, InstallReceiver.class);
            int fl = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            PendingIntent pend = PendingIntent.getBroadcast(c, 7, i, fl);
            s.commit(pend.getIntentSender());
        } finally {
            con.disconnect();
        }
    }
}
