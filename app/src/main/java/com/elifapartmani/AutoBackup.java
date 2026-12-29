package com.elifapartmani;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;

import org.json.JSONObject;

import java.io.File;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Otomatik yedek:
 *  - Uygulamanın kendi klasörüne her gün iki kopya: günün ilki (üstüne yazılmaz) ve en son hali. Son 14 gün saklanır.
 *  - Kullanıcı bir klasör seçtiyse her gün o klasöre de bir dosya (son 30 gün saklanır).
 */
final class AutoBackup {
    private AutoBackup() {}

    private static final String PREF = "otomatik_yedek";
    private static final String PREFIX = "elif-apartmani-otomatik-";

    private static SharedPreferences sp(Context c) {
        return c.getSharedPreferences(PREF, Context.MODE_PRIVATE);
    }

    static void setFolder(Context c, Uri tree) {
        try {
            c.getContentResolver().takePersistableUriPermission(tree,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        } catch (Exception ignored) {
        }
        sp(c).edit().putString("klasor", tree.toString()).putString("son", "").putString("hata", "").apply();
    }

    static void clearFolder(Context c) {
        sp(c).edit().remove("klasor").remove("son").remove("hata").apply();
    }

    /** Sayfaya gösterilecek durum: klasör adı, son yedek günü, varsa hata. */
    static String info(Context c) {
        try {
            JSONObject o = new JSONObject();
            String k = sp(c).getString("klasor", null);
            o.put("klasor", k == null ? "" : folderLabel(Uri.parse(k)));
            o.put("son", sp(c).getString("son", ""));
            o.put("hata", sp(c).getString("hata", ""));
            o.put("ic", sp(c).getString("ic_son", ""));
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private static String folderLabel(Uri tree) {
        try {
            String id = DocumentsContract.getTreeDocumentId(tree);
            int i = id.indexOf(':');
            String path = i >= 0 ? id.substring(i + 1) : id;
            return path.isEmpty() ? "Telefon hafızası (ana klasör)" : path;
        } catch (Exception e) {
            return "Seçilen klasör";
        }
    }

    /** Günde bir kez yedek alır; force=true ise bugün alınmış olsa da yeniler. */
    static synchronized void run(Context c, boolean force) {
        String data = temiz(c);
        if (data.isEmpty()) return;
        String bugun = Reminders.today();

        // 1) Uygulamanın kendi klasörü: günün ilk kopyası durur, sonrakiler "-son" dosyasını yeniler
        boolean ilkVar = new File(c.getFilesDir(), "yedek-" + bugun + ".json").exists();
        if (force || !ilkVar) {
            if (Storage.write(c, "yedek-" + bugun + (ilkVar ? "-son" : "") + ".json", data)) {
                pruneInternal(c, 14);
                sp(c).edit().putString("ic_son", bugun).apply();
            }
        }
        klasoreYaz(c, data, bugun, force);
    }

    /** Kayıtların tamamı değiştirilmeden önceki hal; o günün öbür kopyalarından ayrı durur. */
    static synchronized boolean nokta(Context c) {
        String data = temiz(c);
        java.util.Calendar t = java.util.Calendar.getInstance();
        return !data.isEmpty() && Storage.write(c, String.format(java.util.Locale.US, "yedek-%s-once-%02d%02d%02d.json", Reminders.today(),
                t.get(java.util.Calendar.HOUR_OF_DAY), t.get(java.util.Calendar.MINUTE), t.get(java.util.Calendar.SECOND)), data);
    }

    /** Telefonun kendi klasöründeki yedekler, en yeni başta. */
    static File[] icYedekler(Context c) {
        File[] fs = c.getFilesDir().listFiles((dir, n) -> n.matches("yedek-\\d{4}-\\d{2}-\\d{2}(-son|-once-\\d{6})?\\.json"));
        if (fs == null) return new File[0];
        Arrays.sort(fs, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
        return fs;
    }

    static String liste(Context c) {
        org.json.JSONArray l = new org.json.JSONArray();
        try {
            for (File f : icYedekler(c)) l.put(new JSONObject().put("ad", f.getName()).put("boy", f.length()).put("zaman", f.lastModified()));
        } catch (Exception ignored) {
        }
        return l.toString();
    }

    static String oku(Context c, String ad) {
        for (File f : icYedekler(c)) if (f.getName().equals(ad)) return Storage.read(c, ad);
        return "";
    }

    /** Kayıtların yedeğe konacak hali. */
    private static String temiz(Context c) {
        String data = Storage.read(c, Storage.VERI);
        if (data.isEmpty()) return "";
        // Giriş bilgileri ve eşitleme izleri ("_" ile başlayan alanlar) yedeğe konmaz
        try {
            JSONObject o = new JSONObject(data);
            java.util.List<String> sil = new java.util.ArrayList<>();
            java.util.Iterator<String> it = o.keys();
            while (it.hasNext()) {
                String k = it.next();
                if (k.startsWith("_")) sil.add(k);
            }
            for (String k : sil) o.remove(k);
            // Boş kayıt (çıkışta silinmiş telefon) yedeklenmez, dolu yedeklerin yerini almaz
            org.json.JSONArray da = o.optJSONArray("daireler");
            return da == null || da.length() == 0 ? "" : o.toString();
        } catch (Exception e) {
            return "";
        }
    }

    private static void klasoreYaz(Context c, String data, String bugun, boolean force) {
        // 2) Kullanıcının seçtiği klasöre günlük dosya
        String k = sp(c).getString("klasor", null);
        if (k == null) return;
        if (!force && bugun.equals(sp(c).getString("son", ""))) return;
        try {
            Uri tree = Uri.parse(k);
            ContentResolver cr = c.getContentResolver();
            String rootId = DocumentsContract.getTreeDocumentId(tree);
            Uri parent = DocumentsContract.buildDocumentUriUsingTree(tree, rootId);
            String name = PREFIX + bugun + ".json";
            int yeniBoy = data.getBytes(StandardCharsets.UTF_8).length;
            // Bugünkü dosya belirgin biçimde daha doluysa üstüne yazılmaz, yanına ayrı dosya konur

            List<String[]> files = list(cr, tree, rootId);
            Uri target = null;
            for (String[] f : files) {
                if (!name.equals(f[1])) continue;
                if (Long.parseLong(f[2]) > yeniBoy * 1.4) name = PREFIX + bugun + "-kucuk.json";
                else target = DocumentsContract.buildDocumentUriUsingTree(tree, f[0]);
            }
            if (target == null) for (String[] f : files) {
                if (name.equals(f[1])) target = DocumentsContract.buildDocumentUriUsingTree(tree, f[0]);
            }
            if (target == null) target = DocumentsContract.createDocument(cr, parent, "application/json", name);
            if (target == null) throw new Exception("Dosya oluşturulamadı");
            try (OutputStream os = cr.openOutputStream(target, "wt")) {
                os.write(data.getBytes(StandardCharsets.UTF_8));
            }

            // En yeni 30 dosyayı tut
            List<String[]> eski = new ArrayList<>();
            for (String[] f : list(cr, tree, rootId)) {
                if (f[1] != null && f[1].startsWith(PREFIX)) eski.add(f);
            }
            Collections.sort(eski, (a, b) -> a[1].compareTo(b[1]));
            for (int i = 0; i < eski.size() - 30; i++) {
                try {
                    DocumentsContract.deleteDocument(cr, DocumentsContract.buildDocumentUriUsingTree(tree, eski.get(i)[0]));
                } catch (Exception ignored) {
                }
            }
            sp(c).edit().putString("son", bugun).putString("hata", "").apply();
        } catch (Exception e) {
            sp(c).edit().putString("hata", "Seçilen klasöre yazılamadı. Klasörü yeniden seçin.").apply();
        }
    }

    private static List<String[]> list(ContentResolver cr, Uri tree, String parentId) {
        List<String[]> out = new ArrayList<>();
        Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentId);
        try (Cursor cur = cr.query(children, new String[]{
                DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_SIZE}, null, null, null)) {
            if (cur != null) {
                while (cur.moveToNext()) out.add(new String[]{cur.getString(0), cur.getString(1), String.valueOf(cur.getLong(2))});
            }
        } catch (Exception ignored) {
        }
        return out;
    }

    /** Son "keep" günün yedekleri kalır. */
    private static void pruneInternal(Context c, int keep) {
        java.util.TreeSet<String> gunler = new java.util.TreeSet<>();
        File[] fs = icYedekler(c);
        for (File f : fs) gunler.add(f.getName().substring(6, 16));
        while (gunler.size() > keep) {
            String g = gunler.pollFirst();
            for (File f : fs) if (f.getName().startsWith("yedek-" + g)) f.delete();
        }
    }
}
