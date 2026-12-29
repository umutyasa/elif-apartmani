package com.elifapartmani;

import android.annotation.SuppressLint;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * Uygulama kapalıyken günde birkaç kez eşitler; bildirimler ve kutucuk öbür telefonlardan gelen kayıtlarla güncel kalır.
 * Ekransız bir sayfa aynı eşitleme kodunu çalıştırır. Uygulama açılırsa bu sayfa hemen kapatılır: kayıt dosyasına tek yerden yazılır.
 */
public class ArkaPlan extends JobService {
    static final int IS = 21;
    private static final long ARA = 6 * 60 * 60 * 1000L;
    private static final long SURE = 90 * 1000L;
    /** Çalışan iş; yalnız ana iş parçacığında okunur ve yazılır. */
    private static ArkaPlan calisan;

    private final Handler el = new Handler(Looper.getMainLooper());
    private WebView web;
    private JobParameters is;

    static void kur(Context c) {
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (js == null || js.getPendingJob(IS) != null) return;
        try {
            js.schedule(new JobInfo.Builder(IS, new ComponentName(c, ArkaPlan.class))
                    .setPeriodic(ARA).setPersisted(true).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
        } catch (Exception e) {
            Log.w("Elif", "arka plan kurulamadı", e);
        }
    }

    /** Uygulama açılırken çağrılır. */
    static void durdur() {
        if (calisan != null) calisan.bitir("uygulama açıldı", false);
    }

    @Override
    public boolean onStartJob(JobParameters p) {
        if (MainActivity.sayfaAcik()) {
            // Uygulama bellekte: aynı sayfa eşitler
            Log.i("Elif", "arka plan: açık sayfa eşitliyor");
            MainActivity.sayfadaCalistir("window.arkaEsitle && window.arkaEsitle()");
            getSharedPreferences("uygulama", MODE_PRIVATE).edit().putLong("arka_son", System.currentTimeMillis()).apply();
            return false;
        }
        if (Storage.read(this, "oturum.json").isEmpty()) return false;
        is = p;
        calisan = this;
        try {
            sayfaAc();
        } catch (Exception e) {
            Log.w("Elif", "arka plan sayfası açılamadı", e);
            calisan = null;
            web = null;
            return false;
        }
        el.postDelayed(() -> bitir("süre doldu", false), SURE);
        return true;
    }

    @SuppressLint({"SetJavaScriptEnabled", "JavascriptInterface"})
    private void sayfaAc() {
        web = new WebView(getApplicationContext());
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                bitir("sayfa kapandı", false);
                return true;
            }
        });
        web.addJavascriptInterface(new ArkaKopru(getApplicationContext()), "Android");
        web.loadUrl(Updater.startUrl(this));
    }

    @Override
    public boolean onStopJob(JobParameters p) {
        bitir("sistem durdurdu", false);
        return false;
    }

    private void bitir(String neden, boolean tamam) {
        if (calisan != this) return;
        calisan = null;
        el.removeCallbacksAndMessages(null);
        Log.i("Elif", "arka plan bitti: " + neden);
        if (tamam) getSharedPreferences("uygulama", MODE_PRIVATE).edit().putLong("arka_son", System.currentTimeMillis()).apply();
        WebView w = web;
        web = null;
        if (w != null) {
            w.removeJavascriptInterface("Android");
            w.stopLoading();
            w.destroy();
        }
        jobFinished(is, false);
    }

    /** Sayfaya "ekransız çalışıyorsun" der; düğme, dosya, arama gibi işler burada yoktur. */
    private class ArkaKopru extends Kopru {
        ArkaKopru(Context c) {
            super(c);
        }

        @Override
        void js(String kod) {
            el.post(() -> {
                if (web != null) web.evaluateJavascript(kod, null);
            });
        }

        @JavascriptInterface
        public boolean arkaPlan() {
            return true;
        }

        @JavascriptInterface
        public void arkaBitti(boolean tamam) {
            el.post(() -> bitir(tamam ? "eşitlendi" : "eşitlenemedi", tamam));
        }
    }
}
