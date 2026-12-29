package com.elifapartmani;

import android.content.Context;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** Verileri telefonun uygulamaya özel klasöründe saklar. */
final class Storage {
    private Storage() {}

    static final String VERI = "data.json";
    /** Önceki hal en çok bu sıklıkla yenilenir; art arda kayıtta her seferinde kopya alınmaz. */
    private static final long ONCEKI_ARA = 10 * 60 * 1000L;
    /** Son okumada asıl dosya bozuk çıktıysa hangi kopyanın açıldığı ("" = sorun yok). */
    static volatile String kurtarilan = "";

    static String read(Context c, String name) {
        File f = new File(c.getFilesDir(), name);
        if (!f.exists()) return "";
        try (FileInputStream in = new FileInputStream(f)) {
            return MainActivity.readAll(in);
        } catch (Exception e) {
            return "";
        }
    }

    /** Önce geçici dosyaya yazar, diske indiğinden emin olunca yerine koyar: yarım dosya kalmaz. Yer yoksa false. */
    static synchronized boolean write(Context c, String name, String content) {
        File dir = c.getFilesDir();
        File tmp = new File(dir, name + ".tmp");
        File target = new File(dir, name);
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(content.getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        } catch (Exception e) {
            tmp.delete();
            return false;
        }
        return tmp.renameTo(target);
    }

    /** Kayıt dosyası: bir önceki hal .bak olarak durur, asıl dosya hiçbir an ortadan kalkmaz. */
    static synchronized boolean veriYaz(Context c, String content) {
        File target = new File(c.getFilesDir(), VERI);
        File bak = new File(c.getFilesDir(), VERI + ".bak");
        if (target.length() > 0 && System.currentTimeMillis() - bak.lastModified() > ONCEKI_ARA && saglam(read(c, VERI))) {
            File tmp = new File(c.getFilesDir(), VERI + ".bak.tmp");
            if (kopyala(target, tmp)) tmp.renameTo(bak); else tmp.delete();
        }
        return write(c, VERI, content);
    }

    static synchronized String veriOku(Context c) {
        kurtarilan = "";
        String s = read(c, VERI);
        if (saglam(s)) return s;
        File asil = new File(c.getFilesDir(), VERI);
        boolean vardi = asil.exists();
        String b = read(c, VERI + ".bak");
        if (saglam(b)) {
            kurtarilan = "onceki";
        } else {
            for (File f : AutoBackup.icYedekler(c)) {
                b = read(c, f.getName());
                if (saglam(b)) {
                    kurtarilan = f.getName();
                    break;
                }
            }
        }
        if (kurtarilan.isEmpty()) return vardi ? s : "";
        // Bozuk dosya incelenebilsin diye saklanır, üstüne yazılmaz
        if (vardi) kopyala(asil, new File(c.getFilesDir(), "bozuk.json"));
        return b;
    }

    private static boolean saglam(String s) {
        if (s == null) return false;
        String t = s.trim();
        return t.length() > 1 && t.charAt(0) == '{' && t.charAt(t.length() - 1) == '}';
    }

    static boolean kopyala(File kaynak, File hedef) {
        try (InputStream in = new FileInputStream(kaynak); FileOutputStream out = new FileOutputStream(hedef)) {
            aktar(in, out);
            out.getFD().sync();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    static void aktar(InputStream in, OutputStream out) throws Exception {
        byte[] buf = new byte[64 * 1024];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
    }

    /** Telefondan çıkışta "kayıtları da sil" seçilirse: kayıtlar, yedekler, fotoğraflar, bildirim geçmişi. */
    static synchronized void hepsiniSil(Context c) {
        File[] l = c.getFilesDir().listFiles();
        if (l != null) for (File f : l) {
            String n = f.getName();
            if (n.startsWith("data.json") && !n.equals(VERI) || n.startsWith("yedek-") || n.startsWith("bildirim_log")
                    || n.startsWith("reminders.json") || n.startsWith("oturum.json") || n.startsWith("bozuk")) f.delete();
        }
        sil(new File(c.getFilesDir(), "foto"));
        sil(new File(c.getCacheDir(), "paylas"));
        sil(new File(c.getCacheDir(), "kamera"));
    }

    static void sil(File d) {
        File[] fs = d.listFiles();
        if (fs != null) for (File f : Arrays.asList(fs)) sil(f);
        d.delete();
    }
}
