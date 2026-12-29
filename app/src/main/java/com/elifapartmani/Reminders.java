package com.elifapartmani;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Calendar;
import java.util.Locale;

/** Günlük kontrol alarmı ve bildirim gösterme. */
final class Reminders {
    private Reminders() {}

    static final String CHANNEL = "odeme_hatirlatma";
    static final String ACTION_DAILY = "com.elifapartmani.GUNLUK_KONTROL";

    static void ensureChannel(Context c) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            if (nm != null && nm.getNotificationChannel(CHANNEL) == null) {
                NotificationChannel ch = new NotificationChannel(CHANNEL, "Ödeme hatırlatmaları",
                        NotificationManager.IMPORTANCE_HIGH);
                ch.setDescription("Kira ve kömür ödeme günü yaklaşınca veya geciktiğinde uyarır");
                nm.createNotificationChannel(ch);
            }
        }
    }

    static boolean allowed(Context c) {
        if (Build.VERSION.SDK_INT >= 33
                && c.checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            return false;
        }
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        return nm == null || nm.areNotificationsEnabled();
    }

    private static int hour(Context c) {
        try {
            String s = Storage.read(c, "reminders.json");
            if (s.isEmpty()) return 10;
            int h = new JSONObject(s).optInt("saat", 10);
            return (h < 0 || h > 23) ? 10 : h;
        } catch (Exception e) {
            return 10;
        }
    }

    static void scheduleDaily(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        Intent i = new Intent(c, ReminderReceiver.class).setAction(ACTION_DAILY);
        PendingIntent pi = PendingIntent.getBroadcast(c, 1, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Calendar cal = Calendar.getInstance();
        cal.set(Calendar.HOUR_OF_DAY, hour(c));
        cal.set(Calendar.MINUTE, 0);
        cal.set(Calendar.SECOND, 0);
        cal.set(Calendar.MILLISECOND, 0);
        if (cal.getTimeInMillis() <= System.currentTimeMillis()) cal.add(Calendar.DAY_OF_MONTH, 1);
        am.cancel(pi);
        // Tek seferlik, telefon uykudayken de çalışan alarm; her çalıştığında ertesi gün için yeniden kurulur
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, cal.getTimeInMillis(), pi);
    }

    static String today() {
        Calendar cal = Calendar.getInstance();
        return String.format(Locale.US, "%04d-%02d-%02d",
                cal.get(Calendar.YEAR), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.DAY_OF_MONTH));
    }

    /** Bugüne ait (ve telefon kapalıyken kaçırılan son günlere ait) hatırlatmaları gösterir. */
    static void runCheck(Context c) {
        SharedPreferences sp = c.getSharedPreferences("hatirlatma", Context.MODE_PRIVATE);
        String bugun = today();
        String son = sp.getString("son_kontrol", "");
        if (bugun.equals(son)) return;
        try {
            String s = Storage.read(c, "reminders.json");
            if (!s.isEmpty()) {
                JSONArray items = new JSONObject(s).optJSONArray("items");
                java.util.List<JSONObject> l = new java.util.ArrayList<>();
                if (items != null) for (int k = 0; k < items.length(); k++) {
                    JSONObject it = items.getJSONObject(k);
                    String tarih = it.optString("tarih");
                    boolean kacirilan = !son.isEmpty() && tarih.compareTo(son) > 0 && tarih.compareTo(bugun) < 0;
                    if (tarih.equals(bugun) || kacirilan) l.add(it);
                }
                // Hepsi listeye yazılır; telefon günlerce kapalı kaldıysa ekrana yalnız en yeni 6 tanesi çıkar
                java.util.Collections.sort(l, (a, b) -> a.optString("tarih").compareTo(b.optString("tarih")));
                String ek = eskiBilgi(c);
                for (int k = 0; k < l.size(); k++) {
                    JSONObject it = l.get(k);
                    if (k >= l.size() - 6) post(c, 100 + k % 100, it.optString("baslik"), it.optString("metin") + ek, it.optString("tur"), it.optJSONArray("daireler"));
                    log(c, it.optString("tur"), it.optString("baslik"), it.optString("metin"), it.optJSONArray("daireler"));
                }
            }
        } catch (Exception ignored) {
        }
        sp.edit().putString("son_kontrol", bugun).apply();
    }

    /** Ortak kayıt iki günden uzun süredir alınamadıysa bilginin tarihi bildirime yazılır. */
    private static String eskiBilgi(Context c) {
        long z = c.getSharedPreferences("uygulama", Context.MODE_PRIVATE).getLong("senk_son", 0);
        if (z == 0 || System.currentTimeMillis() - z < 48 * 3600 * 1000L) return "";
        return "\n(" + new java.text.SimpleDateFormat("d MMMM", new Locale("tr", "TR")).format(new java.util.Date(z)) + " tarihli bilgi)";
    }

    /** Uygulama kilidi açıkken bildirimde ve kutucukta ad, tutar görünmez. */
    static boolean gizli(Context c) {
        return c.getSharedPreferences("uygulama", Context.MODE_PRIVATE).getBoolean("kilit", false);
    }

    /** Bildirim sağlığı sayfası için durum. */
    static String saglik(Context c) {
        JSONObject o = new JSONObject();
        try {
            SharedPreferences u = c.getSharedPreferences("uygulama", Context.MODE_PRIVATE);
            o.put("izin", allowed(c));
            boolean kanal = true;
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationManager nm = c.getSystemService(NotificationManager.class);
                NotificationChannel ch = nm == null ? null : nm.getNotificationChannel(CHANNEL);
                kanal = ch == null || ch.getImportance() != NotificationManager.IMPORTANCE_NONE;
            }
            o.put("kanal", kanal);
            android.os.PowerManager pm = (android.os.PowerManager) c.getSystemService(Context.POWER_SERVICE);
            o.put("pilSerbest", pm != null && pm.isIgnoringBatteryOptimizations(c.getPackageName()));
            boolean kisitli = false;
            if (Build.VERSION.SDK_INT >= 28) {
                android.app.ActivityManager am = (android.app.ActivityManager) c.getSystemService(Context.ACTIVITY_SERVICE);
                kisitli = am != null && am.isBackgroundRestricted();
            }
            o.put("kisitli", kisitli);
            o.put("sonKontrol", c.getSharedPreferences("hatirlatma", Context.MODE_PRIVATE).getString("son_kontrol", ""));
            o.put("sonArka", u.getLong("arka_son", 0));
            o.put("sonSenk", u.getLong("senk_son", 0));
            o.put("marka", Build.MANUFACTURER);
        } catch (Exception ignored) {
        }
        return o.toString();
    }

    /** Bugünün bildirim saati geçtiyse (telefon kapalıyken kaçırılmış olabilir) kontrolü hemen yapar. */
    static void runIfDue(Context c) {
        if (Calendar.getInstance().get(Calendar.HOUR_OF_DAY) >= hour(c)) runCheck(c);
    }

    /** Gönderilen her bildirimi uygulamadaki "Bildirimler" sayfası için saklar (en yeni başta, en fazla 400). */
    static synchronized void log(Context c, String tur, String baslik, String metin, JSONArray daireler) {
        try {
            String raw = Storage.read(c, "bildirim_log.json");
            JSONArray eski = raw.isEmpty() ? new JSONArray() : new JSONArray(raw);
            JSONObject o = new JSONObject();
            Calendar cal = Calendar.getInstance();
            o.put("zaman", String.format(Locale.US, "%04d-%02d-%02d %02d:%02d:%02d",
                    cal.get(Calendar.YEAR), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.DAY_OF_MONTH),
                    cal.get(Calendar.HOUR_OF_DAY), cal.get(Calendar.MINUTE), cal.get(Calendar.SECOND)));
            o.put("tur", tur == null ? "" : tur);
            o.put("baslik", baslik);
            o.put("metin", metin);
            o.put("daireler", daireler == null ? new JSONArray() : daireler);
            JSONArray yeni = new JSONArray();
            yeni.put(o);
            for (int i = 0; i < eski.length() && i < 399; i++) yeni.put(eski.get(i));
            Storage.write(c, "bildirim_log.json", yeni.toString());
        } catch (Exception ignored) {
        }
    }

    static void post(Context c, int id, String title, String text) {
        post(c, id, title, text, null, null);
    }

    static void post(Context c, int id, String title, String text, String tur, JSONArray daireler) {
        ensureChannel(c);
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        if (gizli(c) && id != 999) text = "Ayrıntı için uygulamayı açın.";
        Intent open = new Intent(c, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(c, id, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(c, CHANNEL)
                : new Notification.Builder(c);
        b.setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setColor(0xFF1D5B8F)
                .setAutoCancel(true)
                .setContentIntent(pi);
        // Kira bildiriminde uygulamayı açmadan ödeme işaretlemek için düğme
        if (tur != null && tur.startsWith("kira") && daireler != null && daireler.length() > 0) {
            Intent odendi = new Intent(c, MainActivity.class);
            odendi.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            odendi.putExtra("eylem", "odendi");
            odendi.putExtra("daireler", daireler.toString());
            odendi.putExtra("bildirimId", id);
            PendingIntent po = PendingIntent.getActivity(c, 5000 + id, odendi,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            b.addAction(new Notification.Action.Builder(null, "Ödendi işaretle", po).build());
        }
        if (Build.VERSION.SDK_INT < 26) b.setPriority(Notification.PRIORITY_HIGH);
        try {
            nm.notify(id, b.build());
        } catch (SecurityException ignored) {
        }
    }
}
