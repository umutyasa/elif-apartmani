'use strict';
/* Elif Apartmanı – ortak kayıt (Firebase eşitleme)
   Kayıtlar Firestore'da tutulur: apartman/elif/{daireler|odemeler|notlar|silinenler|genel}/{id}
   Her belge: json (kaydın kendisi), kim (giren e‑posta), silindi, zaman (sunucu saati), surum (yazan uygulamanın sürümü).
   İstekleri telefon tarafı yapar (Android.http), sayfa sadece JSON hazırlar.

   Kural: önce al, sonra gönder.
   DB._yansi  son ortak hal; üç yönlü birleştirmenin tabanı (kol → kimlik → JSON)
   DB._ut     sunucudaki belgenin bilinen sürümü (updateTime). Yazma buna bağlıdır: belge bu arada değiştiyse sunucu
              yazmayı reddeder, belge yeniden alınır, birleştirilir, tekrar denenir. Ödemelerinki yalnız bellekte durur.
   DB._son    her bölümde en son görülen kaydın sunucu saati
   DB._giden  yanıtı henüz gelmemiş yazma; yanıt yolda kaybolursa sunucudan dönen kayıt bununla tanınır
   DB._ilk    girişten sonraki ilk alma bitmedi: bitene kadar hiçbir şey gönderilmez
   DB._tam    yedek yüklendi, ortak kayda tam aktarımı bitmedi
   DB._ek     ilk girişte bu telefonda olup ortak kayıtta bulunmayan kayıtlar; kullanıcıya sorulur
   DB._dustu  oturumu kendiliğinden kapanan e‑posta; kayıtlar bekler, girişten sonra gider */

var FB = {
  apiKey: 'AIzaSyDVMoD8inHUc3hl87P4jj3gmEEDmQl2GKs',
  proje: 'elif-apartmani',
  kok: 'apartman/elif'
};
var FS_BELGE = 'projects/' + FB.proje + '/databases/(default)/documents/';
var FS_URL = 'https://firestore.googleapis.com/v1/projects/' + FB.proje + '/databases/(default)/documents';
var LISTELER = ['daireler', 'odemeler', 'notlar', 'silinenler'];
var KOLLAR = LISTELER.concat(['genel']);
var GENEL_ALAN = ['ayarlar', 'komur', 'taksitler', 'giderler', 'konaklamalar', 'konSilinen', 'giderSilinen'];
var UT_KALICI = { daireler: 1, notlar: 1, genel: 1 };
var HTTP_SURE = 90000;        /* yanıt gelmeyen istek bu sürede bırakılır */
var BELGE_SINIRI = 1000000;   /* Firestore bir belgede en çok 1.048.576 bayt kabul eder */
var GERI_BAK = 120000;        /* sunucuda geç görünen kayıt atlanmasın diye son 2 dakika yeniden sorulur */
var TUR_SINIRI = 6;
var FOTO_COK = 'Fotoğrafları çok yer kaplıyor. Birkaçını silince gönderilir.';
var SENK = { mesgul: false, tekrar: false, kuyruk: Promise.resolve(), nesil: 0, zaman: null, hata: '', hataTur: '', zamanlayici: null,
  bekleyen: 0, giden: 0, farkIz: null, kayma: 0, okuma: '', oturmus: {}, ut: {}, hatali: {}, yenileme: null, degisti: false, kaydet: false, cizBekliyor: false, arada: null, telefonlar: null };

/* ---------- HTTP ---------- */
/* Kimlikler her açılışta farklı başlar: sayfa yenilenmeden önceki isteğin geç yanıtı yeni isteğe karışmaz */
var HTTP_CB = {}, HTTP_N = 0, HTTP_ON = 'h' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6) + '-';
W.onHttp = function (id, code, body) {
  var f = HTTP_CB[id];
  delete HTTP_CB[id];
  if (f) f({ code: code, body: body });
};
function http(method, url, body, headers) {
  return new Promise(function (resolve) {
    if (!(BR && BR.http)) { resolve({ code: 0, body: 'Bu sürümde eşitleme yok' }); return; }
    var id = HTTP_ON + (++HTTP_N);
    var sure = setTimeout(function () { delete HTTP_CB[id]; resolve({ code: 0, body: 'zaman aşımı' }); }, HTTP_SURE);
    HTTP_CB[id] = function (r) { clearTimeout(sure); resolve(r); };
    BR.http(id, method, url, body || '', JSON.stringify(headers || {}));
  });
}
function jsonMu(t) { try { return JSON.parse(t); } catch (e) { return null; } }
function bekle(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
function baytSay(s) { return typeof TextEncoder === 'undefined' ? s.length * 2 : new TextEncoder().encode(s).length; }

/* ---------- Hatalar ---------- */
function senkHata(mesaj, tur) { var e = new Error(mesaj); e.tur = tur; return e; }
function govdeHatasi(r) { var j = jsonMu(r.body); if (Array.isArray(j)) j = j[0]; return j && j.error || {}; }
/* ag: yanıt yok · cakisma: belge bu arada değişmiş · kayit: tek kayıt kabul edilmedi · izin/anahtar/kota/sunucu: hepsi durur */
function hataTuru(r) {
  var s = govdeHatasi(r).status || '';
  if (!r.code) return 'ag';
  if (r.code === 401 || s === 'UNAUTHENTICATED') return 'anahtar';
  if (r.code === 403 || s === 'PERMISSION_DENIED') return 'izin';
  if (r.code === 429 || s === 'RESOURCE_EXHAUSTED') return 'kota';
  if (r.code === 409 || r.code === 404 || /^(FAILED_PRECONDITION|ALREADY_EXISTS|NOT_FOUND|ABORTED)$/.test(s)) return 'cakisma';
  if (r.code >= 500) return 'sunucu';
  return 'kayit';
}
function hataMetni(r) {
  var h = govdeHatasi(r), m = h.message || h.status || '';
  var T = {
    EMAIL_NOT_FOUND: 'Bu e‑posta ile kayıtlı hesap yok.',
    INVALID_PASSWORD: 'Şifre yanlış.',
    INVALID_LOGIN_CREDENTIALS: 'E‑posta ya da şifre yanlış.',
    USER_DISABLED: 'Bu hesap kapatılmış.',
    TOO_MANY_ATTEMPTS_TRY_LATER: 'Çok fazla deneme yapıldı, biraz sonra tekrar deneyin.',
    INVALID_EMAIL: 'E‑posta adresi geçersiz.',
    PERMISSION_DENIED: 'Bu hesabın ortak kayıtlara erişim izni yok.',
    UNAUTHENTICATED: 'Oturum doğrulanamadı, yeniden denenecek.',
    RESOURCE_EXHAUSTED: 'Günlük ücretsiz kullanım doldu. Kayıtlar telefonda duruyor, yarın gönderilecek.'
  };
  for (var k in T) if (String(m).indexOf(k) === 0 || h.status === k) return T[k];
  if (!r.code) return 'İnternete bağlanılamadı.';
  if (r.code >= 500) return 'Sunucu şu anda yanıt vermiyor.';
  return m || ('Hata ' + r.code);
}
/* Yedek yüklenirken ya da çıkış yapılırken yolda olan eski yanıtlar yeni kayıtlara karışmaz */
function nesilDenetle(n) { if (n !== SENK.nesil) throw senkHata('', 'iptal'); }

/* ---------- Oturum ---------- */
function oturum() { return DB._oturum || null; }
function senkAcik() { return !!(oturum() && BR && BR.http); }
function webSurum() { try { return BR && BR.webVersion ? +BR.webVersion() || 0 : 0; } catch (e) { return 0; } }
/* Taban var mı: bu telefon ortak kaydı daha önce almış mı? */
function tabanVar() { var y = DB._yansi; return !!(y && y.daireler && Object.keys(y.daireler).length); }
function girisYap(email, sifre) {
  return http('POST', 'https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=' + FB.apiKey,
    JSON.stringify({ email: email, password: sifre, returnSecureToken: true }), { 'Content-Type': 'application/json' })
    .then(function (r) {
      var j = jsonMu(r.body);
      if (r.code !== 200 || !j || !j.idToken) throw senkHata(hataMetni(r), hataTuru(r));
      DB._oturum = { email: j.email, uid: j.localId, idToken: j.idToken, refreshToken: j.refreshToken,
        bitis: Date.now() + (parseInt(j.expiresIn, 10) || 3600) * 1000 - 60000 };
      delete DB._dustu;
      if (!tabanVar()) DB._ilk = DB._ilk || 'al';
      kaydetYerel();
      return kilitle(function () {
        return DB._ilk ? ilkEsitleme() : DB._tam ? tamAktar().then(function () { return 'yuklendi'; }) : tur(0).then(function (r) { SENK.giden = r.gonderilen; return 'birlesti'; });
      });
    });
}
function sifreSifirla(email) {
  return http('POST', 'https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key=' + FB.apiKey,
    JSON.stringify({ requestType: 'PASSWORD_RESET', email: email }), { 'Content-Type': 'application/json' })
    .then(function (r) { if (r.code !== 200) throw senkHata(hataMetni(r), hataTuru(r)); });
}
/* Taban silinmez: çıkıştan sonra girilen kayıtlar bir sonraki girişte birleşip gönderilir */
function cikisYap() {
  DB._oturum = null; delete DB._dustu;
  SENK.nesil++; SENK.hata = ''; SENK.hataTur = ''; SENK.bekleyen = 0;
  try { if (BR.senkZamani) BR.senkZamani(false); } catch (e) { /* yoksay */ }
  kaydetYerel();
}
function oturumDustu() {
  DB._dustu = (oturum() || {}).email || ''; DB._oturum = null;
  kaydetYerel(); bekleyenSay();
}
function token() {
  var o = oturum();
  if (!o) return Promise.reject(senkHata('Giriş yapılmamış', 'oturum'));
  if (o.idToken && Date.now() < o.bitis) return Promise.resolve(o.idToken);
  if (SENK.yenileme) return SENK.yenileme;
  var p = http('POST', 'https://securetoken.googleapis.com/v1/token?key=' + FB.apiKey,
    'grant_type=refresh_token&refresh_token=' + encodeURIComponent(o.refreshToken), { 'Content-Type': 'application/x-www-form-urlencoded' })
    .then(function (r) {
      var j = jsonMu(r.body);
      if (r.code !== 200 || !j || !j.id_token) {
        if (r.code === 400 && /TOKEN_EXPIRED|USER_DISABLED|USER_NOT_FOUND|INVALID_REFRESH_TOKEN|INVALID_GRANT/.test(r.body)) {
          if (DB._oturum === o) oturumDustu();
          throw senkHata('Oturum kapandı, yeniden giriş yapın.', 'oturum');
        }
        throw senkHata(hataMetni(r), hataTuru(r) === 'kayit' ? 'sunucu' : hataTuru(r));
      }
      o.idToken = j.id_token; o.refreshToken = j.refresh_token;
      o.bitis = Date.now() + (parseInt(j.expires_in, 10) || 3600) * 1000 - 60000;
      SENK.kaydet = true;
      return o.idToken;
    });
  SENK.yenileme = p;
  function bitti() { if (SENK.yenileme === p) SENK.yenileme = null; }
  p.then(bitti, bitti);
  return p;
}
function fsIstek(url, govde, ikinci) {
  return token().then(function (t) {
    return http('POST', url, JSON.stringify(govde), { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + t });
  }).then(function (r) {
    if (r.code === 200) {
      var j = jsonMu(r.body);
      if (j === null) throw senkHata('Yanıt yarım geldi, yeniden denenecek.', 'ag');
      return j;
    }
    var t = hataTuru(r);
    if (t === 'anahtar' && oturum()) { DB._oturum.bitis = 0; if (!ikinci) return fsIstek(url, govde, true); }
    throw senkHata(hataMetni(r), t);
  });
}

/* ---------- Yerel kayıtları belgeye çevirme ---------- */
function genelVeri() {
  var a = Object.assign({}, DB.ayarlar);
  delete a.bildirimGoruldu;
  return { ayarlar: a, komur: DB.komur, taksitler: DB.taksitler, giderler: DB.giderler || [], konaklamalar: DB.konaklamalar || [],
    konSilinen: DB.konSilinen || [], giderSilinen: DB.giderSilinen || [] };
}
function kimlikBirlesim(a, b) {
  var g = {}; (a || []).concat(b || []).forEach(function (id) { g[id] = 1; });
  return Object.keys(g);
}
function yerelHarita() {
  var m = { genel: {} }, e = (oturum() || {}).email || DB._dustu || '';
  LISTELER.forEach(function (kol) {
    m[kol] = {};
    (DB[kol] || []).forEach(function (x) { if (kol === 'odemeler' && !x.kim && e) x.kim = e; m[kol][x.id] = JSON.stringify(x); });
  });
  m.genel.ayar = JSON.stringify(genelVeri());
  return m;
}
function belgeAdi(kol, id) { return FS_BELGE + FB.kok + '/' + kol + '/' + id; }
function belgeYolu(ad) { var p = ad.split('/'); return { kol: p[p.length - 2], id: p[p.length - 1] }; }
function bosYansi() { var y = { genel: {} }; LISTELER.forEach(function (k) { y[k] = {}; }); return y; }
function yansiKol(kol) { var y = DB._yansi || (DB._yansi = bosYansi()); return y[kol] || (y[kol] = {}); }
function utKol(kol) { var u = UT_KALICI[kol] ? (DB._ut || (DB._ut = {})) : SENK.ut; return u[kol] || (u[kol] = {}); }

/* ---------- Üç yönlü birleştirme ---------- */
/* Alan sırası farklı diye kayıt değişmiş sayılmasın */
function kanon(x) {
  if (x === undefined) return '';
  if (x === null || typeof x !== 'object') return JSON.stringify(x);
  if (Array.isArray(x)) return '[' + x.map(kanon).join(',') + ']';
  return '{' + Object.keys(x).sort().filter(function (k) { return x[k] !== undefined; }).map(function (k) { return JSON.stringify(k) + ':' + kanon(x[k]); }).join(',') + '}';
}
function ayniMi(a, b) { return a === b || kanon(a) === kanon(b); }
function duzNesne(x) { return !!x && typeof x === 'object' && !Array.isArray(x); }
/* Listedeki kaydı tanıtan bilgi: kimliği yoksa bu alanlar */
var OGE_ANAHTARI = {
  komur: function (x) { return x.sezon; },
  kiraArtislari: function (x) { return x.ay; },
  aidatGecmis: function (x) { return x.ay; },
  eskiKiracilar: function (x) { return (x.ad || '') + '|' + (x.giris || ''); },
  fotolar: function (x) { return x.ad; }
};
function ogeAnahtari(alan, x) {
  if (!duzNesne(x)) return 'd:' + JSON.stringify(x);
  var k = x.id || (OGE_ANAHTARI[alan] ? OGE_ANAHTARI[alan](x) : '');
  return k ? 'k:' + k : 'o:' + kanon(x);
}
function diziHaritasi(alan, l) {
  var m = {}, sira = [];
  (l || []).forEach(function (x) {
    var k = ogeAnahtari(alan, x), kk = k, n = 1;
    while (kk in m) kk = k + '#' + (++n);
    m[kk] = x; sira.push(kk);
  });
  return { m: m, sira: sira };
}
function odTop(l) { return (l || []).reduce(function (t, o) { return t + (+o.tutar || 0); }, 0); }
/* a: taban, y: bu telefondaki, u: sunucudaki. iz.yerel: aynı alan iki yerde değiştiyse hangisi daha yeni */
function birlestir(alan, a, y, u, iz) {
  /* Günlük'te iki telefondan alınan para toplanır (tutarlar aynı olsa da iki ayrı ödemedir) */
  if (alan === 'alinan' && +a !== +y && +a !== +u && isFinite(+a) && isFinite(+y) && isFinite(+u)) return Math.max(0, +y + +u - +a);
  if (ayniMi(y, u)) return y;
  if (ayniMi(a, y)) return u;
  if (ayniMi(a, u)) return y;
  if (duzNesne(y) && duzNesne(u)) {
    var ta = duzNesne(a) ? a : {}, m = {}, yeniIz = iz, s;
    if (y.deg && u.deg && y.deg !== u.deg) yeniIz = { yerel: y.deg > u.deg, liste: iz.liste, yer: y };
    Object.keys(u).concat(Object.keys(y)).forEach(function (k) {
      if (k in m) return;
      s = birlestir(k, ta[k], y[k], u[k], yeniIz);
      if (s !== undefined) m[k] = s;
    });
    /* Günlük: ödemeler tek tek birleşir; toptan yazılmış kısım ayrıca hesaplanır, aynı ödeme iki kez sayılmaz */
    if (m.odemeler && 'alinan' in m && Array.isArray(m.odemeler)) {
      var toptan = function (x) { return (+x.alinan || 0) - odTop(x.odemeler); }, t = toptan(y), v = toptan(u), z = duzNesne(a) ? toptan(a) : t;
      m.alinan = Math.max(0, (t === z ? v : v === z ? t : t + v - z) + odTop(m.odemeler));
    }
    return m;
  }
  if (Array.isArray(y) && Array.isArray(u)) return diziBirlestir(alan, Array.isArray(a) ? a : [], y, u, iz);
  if (alan === 'deg') return y > u ? y : u;
  if ((alan === 'not' || alan === 'kiraciNot') && y && u) {
    if (String(y).indexOf(u) >= 0) return y;
    if (String(u).indexOf(y) >= 0) return u;
    return u + ' / ' + y;
  }
  iz.liste.push({ alan: alan, kalan: iz.yerel ? y : u, giden: iz.yerel ? u : y, yer: iz.yer });
  return iz.yerel ? y : u;
}
/* Tabanda olup bir tarafta bulunmayan kayıt orada silinmiştir; yalnız bir tarafta olan yeni eklenmiştir */
function diziBirlestir(alan, a, y, u, iz) {
  var A = diziHaritasi(alan, a).m, Y = diziHaritasi(alan, y), U = diziHaritasi(alan, u), gor = {}, l = [];
  U.sira.concat(Y.sira).forEach(function (k) {
    if (gor[k]) return; gor[k] = 1;
    if (k in Y.m && k in U.m) l.push(birlestir(alan, A[k], Y.m[k], U.m[k], iz));
    else if (!(k in A)) l.push(k in Y.m ? Y.m[k] : U.m[k]);
  });
  return l;
}
/* Bir telefonda kiracı çıkışı yapılmış, öbüründe o kiracının bilgisi değişmişse: kiracı bilgileri karışmaz, çıkış geçerli olur */
var KIRACI_ALANI = ['kiraci', 'telefon', 'telefon2', 'tc', 'baslangic', 'girisTarihi', 'sozlesmeBas', 'sozlesmeBit', 'kefilAd', 'kefilTel', 'kiraciNot', 'depozito', 'depozitoAlindi', 'depozitoDurum', 'bos', 'bosBas', 'takipBas'];
function daireTamamla(a, y, u, m) {
  function cikis(d) { return (d && d.eskiKiracilar || []).length; }
  var n = cikis(a), cy = cikis(y) > n, cu = cikis(u) > n;
  if (cy !== cu) KIRACI_ALANI.forEach(function (k) { var v = (cy ? y : u)[k]; if (v === undefined) delete m[k]; else m[k] = v; });
  /* Kira iki telefonda da değiştiyse son artış satırıyla tutar aynı kalsın */
  if (a && !ayniMi(a.kira, y.kira) && !ayniMi(a.kira, u.kira) && !ayniMi(y.kira, u.kira)) {
    var son = (m.kiraArtislari || []).reduce(function (s, x) { return !s || x.ay > s.ay ? x : s; }, null);
    if (son && +son.yeni > 0) m.kira = son.yeni;
  }
  return m;
}
/* Nesnenin kendisi değişmeden içi yenilenir: açık formların elindeki kayıt boşa düşmez */
function yerineYaz(h, v) {
  if (h === v) return;
  Object.keys(h).forEach(function (k) { if (!(k in v)) delete h[k]; });
  Object.keys(v).forEach(function (k) {
    var e = h[k], n = v[k];
    if (duzNesne(e) && duzNesne(n)) yerineYaz(e, n);
    else if (Array.isArray(e) && Array.isArray(n)) diziYaz(k, e, n);
    else h[k] = n;
  });
}
function diziYaz(alan, h, v) {
  if (h === v) return;
  var m = diziHaritasi(alan, h).m;
  var l = v.map(function (x) {
    var e = duzNesne(x) ? m[ogeAnahtari(alan, x)] : null;
    if (!e || e === x) return x;
    yerineYaz(e, x); return e;
  });
  h.length = 0; l.forEach(function (x) { h.push(x); });
}

/* ---------- Form açıkken gelen değişiklik ---------- */
/* Açık form eski bilgiyi gösterir; kaydedilince öbür telefonun değişikliğini geri çevirmesin diye kaydın gelmeden önceki ve sonraki hali
   saklanır, form kaydedilirken üçü birleşir. Yalnız kayıt gelirken en üstte duran sayfa için geçerlidir. */
function kopya(x) { return JSON.parse(JSON.stringify(x)); }
function ustSayfa() { return YIGIN.length ? YIGIN[YIGIN.length - 1] : 'ana'; }
function aradaYaz(kol, id, once, sonra) {
  if (typeof document === 'undefined') return;
  var u = ustSayfa(), a = SENK.arada, k = kol + '/' + id;
  if (!a || a.ust !== u) a = SENK.arada = { ust: u, l: {} };
  a.l[k] = { kol: kol, id: id, once: a.l[k] ? a.l[k].once : once, sonra: sonra };
}
function aradaBirlestir() {
  var a = SENK.arada; if (!a) return;
  if (a.ust === 'ana' ? YIGIN.length || !SENK.cizBekliyor : a.ust !== ustSayfa()) {
    if (a.ust !== 'ana' && YIGIN.indexOf(a.ust) < 0) SENK.arada = null;
    return;
  }
  SENK.arada = null;
  Object.keys(a.l).forEach(function (k) {
    var x = a.l[k], iz = { yerel: true, liste: [] };
    if (x.kol === 'genel') { var y = genelVeri(); if (!ayniMi(y, x.sonra)) genelYaz(genelBirlestir(x.once, y, x.sonra, iz)); return; }
    var d = DB[x.kol].filter(function (r) { return r.id === x.id; })[0];
    if (d && !ayniMi(d, x.sonra)) yerineYaz(d, birlestir('', x.once, kopya(d), x.sonra, iz));
  });
}

/* ---------- Fark: bu telefonda değişip henüz gitmemiş kayıtlar ---------- */
function fark() {
  if (SENK.farkIz && SENK.farkIz.no === KAYIT_NO && SENK.farkIz.db === DB) return SENK.farkIz.l.slice();
  var m = yerelHarita(), l = [];
  KOLLAR.forEach(function (kol) {
    var y = yansiKol(kol), mk = m[kol];
    Object.keys(mk).forEach(function (id) {
      if (y[id] === mk[id]) return;
      if (y[id] !== undefined && kanon(jsonMu(y[id])) === kanon(jsonMu(mk[id]))) { y[id] = mk[id]; return; }
      l.push({ kol: kol, id: id, json: mk[id] });
    });
    if (kol !== 'genel') Object.keys(y).forEach(function (id) { if (!(id in mk)) l.push({ kol: kol, id: id, json: null }); });
  });
  SENK.farkIz = { no: KAYIT_NO, db: DB, l: l };
  return l.slice();
}
function izAdi(x) { return x.kol + '/' + x.id; }
function bekleyenSay() { SENK.bekleyen = tabanVar() ? fark().length : 0; return SENK.bekleyen; }
/* Değişikliğin yapıldığı an saklanır: internet geç gelirse eski değişiklik yeninin üstüne yazmasın */
function kirliDamgala() {
  if (!tabanVar()) return;
  var eski = DB._kir || {}, yeni = {}, z = DB._sonKayit || Date.now();
  fark().forEach(function (x) {
    var k = izAdi(x), boy = x.json === null ? -1 : x.json.length, e = eski[k];
    yeni[k] = e && e[1] === boy && e[2] === ozet(x.json) ? e : [z, boy, ozet(x.json)];
  });
  DB._kir = yeni;
  SENK.bekleyen = Object.keys(yeni).length;
}
function ozet(s) {
  var h = 5381, i; s = s || '';
  for (i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
  return h;
}

/* ---------- Al ---------- */
function damga(z) { var t = Date.parse(z); return isFinite(t) ? t : 0; }
/* Sunucu saatleri farklı uzunlukta yazılır: …05Z, …05.12Z, …05.123456Z */
function zamanKar(a, b) {
  function duz(z) { var p = String(z || '').replace('Z', '').split('.'); return p[0] + '.' + ((p[1] || '') + '000000000').slice(0, 9); }
  a = duz(a); b = duz(b);
  return a < b ? -1 : a > b ? 1 : 0;
}
function altSinir(kol) {
  var son = (DB._son || {})[kol];
  if (!son || SENK.oturmus[kol] === son) return son || '';
  return new Date(damga(son) - GERI_BAK).toISOString();
}
function belgeOku(d) {
  var f = d.fields || {}, yol = belgeYolu(d.name);
  return { kol: yol.kol, id: yol.id, json: f.json ? f.json.stringValue || '' : '', silindi: !!(f.silindi && f.silindi.booleanValue),
    zaman: f.zaman ? f.zaman.timestampValue : '', kim: f.kim ? f.kim.stringValue || '' : '', surum: f.surum ? +f.surum.integerValue || 0 : 0, ut: d.updateTime || '' };
}
function sorgu(kol, alt) {
  var q = { from: [{ collectionId: kol }], orderBy: [{ field: { fieldPath: 'zaman' } }] };
  if (alt) q.where = { fieldFilter: { field: { fieldPath: 'zaman' }, op: 'GREATER_THAN', value: { timestampValue: alt } } };
  return fsIstek(FS_URL + '/' + FB.kok + ':runQuery', { structuredQuery: q }).then(function (r) {
    var s = { kol: kol, okuma: '', belgeler: [] };
    (Array.isArray(r) ? r : []).forEach(function (x) { if (x.readTime) s.okuma = x.readTime; if (x.document) s.belgeler.push(belgeOku(x.document)); });
    return s;
  });
}
/* Beş bölüm birlikte istenir; biri bile gelmezse hiçbiri işlenmez */
function bolumleriAl(alt) {
  var n = SENK.nesil;
  return token().then(function () { return Promise.all(KOLLAR.map(function (kol) { return sorgu(kol, alt(kol)); })); }).then(function (l) {
    nesilDenetle(n);
    var o = {};
    l.forEach(function (s) { o[s.kol] = s; if (s.okuma) { SENK.okuma = s.okuma; SENK.kayma = damga(s.okuma) - Date.now(); } });
    return o;
  });
}
function sonYaz(s) {
  DB._son = DB._son || {};
  var son = DB._son[s.kol] || '';
  s.belgeler.forEach(function (b) { if (b.zaman && zamanKar(b.zaman, son) > 0) son = b.zaman; });
  if (!son) return;
  DB._son[s.kol] = son;
  if (s.okuma && damga(s.okuma) - damga(son) > GERI_BAK) SENK.oturmus[s.kol] = son;
}
function kazananYerel(kol, id, b) {
  var k = (DB._kir || {})[kol + '/' + id];
  return !k || k[0] + SENK.kayma >= damga(b.zaman);
}
function cakismaYaz(kol, id, l) {
  if (!l.length) return;
  var z = Date.now();
  DB._cakisma = (DB._cakisma || []).concat(l.map(function (x) {
    var kisa = function (v) { return v === undefined || v === null ? '' : typeof v === 'object' ? '…' : String(v).slice(0, 80); };
    return { z: z, kol: kol, id: id, alan: x.alan, kalan: kisa(x.kalan), giden: kisa(x.giden), daire: x.yer && x.yer.daire || '' };
  })).filter(function (x) { return z - x.z < 30 * 86400000; }).slice(-40);
}
/* Eski sürümle yazan telefon başkasının kaydını ezebilir; kimin telefonu güncellenmemiş görünsün */
function eskiSurumIzle(b) {
  if (!DB._senkBas || !b.kim || zamanKar(b.zaman, DB._senkBas) <= 0) return;
  var e = DB._eskiYazan || {}, onceki = e[b.kim] || '';
  if (!b.surum && zamanKar(b.zaman, onceki) > 0) { e[b.kim] = b.zaman; DB._eskiYazan = e; }
  else if (b.surum && onceki && zamanKar(b.zaman, onceki) > 0) { delete e[b.kim]; DB._eskiYazan = e; }
}
function uygula(kol, belgeler) {
  if (!belgeler.length) return;
  var y = yansiKol(kol), ut = utKol(kol), liste = DB[kol], konum = null;
  function bul(id) {
    if (!konum) { konum = {}; liste.forEach(function (x, i) { konum[x.id] = i; }); }
    return id in konum ? konum[id] : -1;
  }
  belgeler.forEach(function (b) {
    if (kol === 'genel' && b.id !== 'ayar') return;
    if (ut[b.id] && zamanKar(b.ut, ut[b.id]) <= 0) return; /* bu hali zaten işlendi */
    ut[b.id] = b.ut;
    if (!b.silindi && y[b.id] === b.json) return;
    SENK.kaydet = true; SENK.farkIz = null;
    eskiSurumIzle(b);
    if (kol === 'genel') { genelUygula(b, y); return; }
    var i = bul(b.id), yerel = i >= 0 ? liste[i] : undefined, taban = tabanOku(kol, b, y);
    if (b.silindi || !b.json) {
      /* Taban yoksa kayıt burada yeniden eklenmiştir (silinenlerden geri alınmış gibi): kalır, yeniden gönderilir */
      if (yerel && taban !== undefined) {
        /* Öbür telefon silerken burada düzeltilmiş ödeme: düzeltilmiş hali “Silinenler”de durur */
        if (kol === 'odemeler' && !ayniMi(taban, yerel) && !DB.silinenler.some(function (x) { return x.id === 's' + b.id; })) DB.silinenler.push({ id: 's' + b.id, odeme: yerel, silinme: bugun(), kim: b.kim });
        liste.splice(i, 1); konum = null; SENK.degisti = true;
      }
      delete y[b.id];
      return;
    }
    var u = jsonMu(b.json); if (!u) return;
    if (!yerel) {
      if (taban === undefined) { liste.push(u); if (konum) konum[b.id] = liste.length - 1; SENK.degisti = true; }
      y[b.id] = b.json; /* tabanı varsa burada silinmiştir: silme gönderilir */
      return;
    }
    var once = kopya(yerel);
    if (y[b.id] !== undefined && JSON.stringify(yerel) === y[b.id]) {
      yerineYaz(yerel, u); y[b.id] = JSON.stringify(yerel); SENK.degisti = true;
      aradaYaz(kol, b.id, once, kopya(yerel)); return;
    }
    var iz = { yerel: kazananYerel(kol, b.id, b), liste: [] }, m = birlestir('', taban, yerel, u, iz);
    if (kol === 'daireler' && !ayniMi(m, u) && !ayniMi(m, yerel)) m = daireTamamla(taban, yerel, u, m);
    cakismaYaz(kol, b.id, iz.liste);
    var ayni = ayniMi(m, u);
    if (!ayniMi(m, yerel)) { yerineYaz(yerel, m); SENK.degisti = true; aradaYaz(kol, b.id, once, kopya(yerel)); }
    y[b.id] = ayni ? JSON.stringify(yerel) : b.json;
  });
}
function tabanOku(kol, b, y) {
  if ((DB._giden || {})[kol + '/' + b.id] === b.json && b.json) return jsonMu(b.json);
  var t = y[b.id] === undefined ? undefined : jsonMu(y[b.id]);
  return t === null ? undefined : t;
}
/* Ortak belge: ayarlar, kömür, taksit, gider ve konaklama ayrı ayrı birleşir. Belgede olmayan bölüm silinmiş sayılmaz (eski sürüm yazmamıştır). */
function genelUygula(b, y) {
  var g = b.silindi ? null : jsonMu(b.json); if (!g) return;
  var yerel = genelVeri(), iz = { yerel: kazananYerel('genel', b.id, b), liste: [] };
  var m = genelBirlestir(tabanOku('genel', b, y) || {}, yerel, g, iz);
  cakismaYaz('genel', b.id, iz.liste);
  if (!ayniMi(m, yerel)) {
    var once = kopya(yerel);
    genelYaz(m); SENK.degisti = true;
    aradaYaz('genel', b.id, once, kopya(genelVeri()));
  }
  var son = JSON.stringify(genelVeri());
  y[b.id] = kanon(jsonMu(son)) === kanon(g) ? son : b.json;
}
function genelBirlestir(taban, yerel, g, iz) {
  var m = {};
  GENEL_ALAN.forEach(function (k) {
    if (g[k] === undefined) { m[k] = yerel[k]; return; }
    var u = k === 'ayarlar' ? Object.assign({}, taban.ayarlar, g.ayarlar) : g[k];
    m[k] = /Silinen$/.test(k) ? kimlikBirlesim(u, yerel[k]) : birlestir(k, taban[k], yerel[k], u, iz);
  });
  [['konaklamalar', 'konSilinen'], ['giderler', 'giderSilinen']].forEach(function (t) {
    var sil = {};
    m[t[1]].forEach(function (id) { sil[id] = 1; });
    m[t[0]] = m[t[0]].filter(function (x) { return x && !sil[x.id]; });
  });
  return m;
}
function genelYaz(m) {
  Object.keys(m.ayarlar).forEach(function (k) {
    if (duzNesne(DB.ayarlar[k]) && duzNesne(m.ayarlar[k])) yerineYaz(DB.ayarlar[k], m.ayarlar[k]); else DB.ayarlar[k] = m.ayarlar[k];
  });
  GENEL_ALAN.slice(1).forEach(function (k) { if (!Array.isArray(DB[k])) DB[k] = []; diziYaz(k, DB[k], m[k]); });
}
function cek() {
  return bolumleriAl(altSinir).then(function (o) {
    KOLLAR.forEach(function (kol) { uygula(kol, o[kol].belgeler); sonYaz(o[kol]); });
  });
}
/* Belirli belgelerin sunucudaki şu anki hali */
function belgeAl(l) {
  var n = SENK.nesil, p = Promise.resolve();
  function dilim(d) {
    return fsIstek(FS_URL + ':batchGet', { documents: d.map(function (x) { return belgeAdi(x.kol, x.id); }) }).then(function (r) {
      nesilDenetle(n);
      if (!Array.isArray(r)) throw senkHata('Yanıt yarım geldi, yeniden denenecek.', 'ag');
      r.forEach(function (x) {
        if (x.found) { var b = belgeOku(x.found); uygula(b.kol, [b]); }
        else if (x.missing) { var yol = belgeYolu(x.missing); delete yansiKol(yol.kol)[yol.id]; delete utKol(yol.kol)[yol.id]; SENK.kaydet = true; SENK.farkIz = null; }
      });
    });
  }
  for (var i = 0; i < l.length; i += 60) (function (d) { p = p.then(function () { return dilim(d); }); })(l.slice(i, i + 60));
  return p;
}

/* ---------- Gönder ---------- */
function yazmaBelgesi(x) {
  var ut = utKol(x.kol)[x.id];
  return { update: { name: belgeAdi(x.kol, x.id), fields: { json: { stringValue: x.json || '' }, kim: { stringValue: (oturum() || {}).email || '' },
      silindi: { booleanValue: x.json === null }, surum: { integerValue: String(webSurum()) } } },
    updateTransforms: [{ fieldPath: 'zaman', setToServerValue: 'REQUEST_TIME' }],
    currentDocument: ut ? { updateTime: ut } : { exists: false } };
}
/* Tek başına kabul edilmeyen kayıt öbürlerini bekletmez; değişince yeniden denenir */
function gonderilecek() {
  return fark().filter(function (x) {
    var k = izAdi(x), h = SENK.hatali[k];
    if (h && h.oz === ozet(x.json)) return false;
    delete SENK.hatali[k];
    if (x.json && x.json.length > BELGE_SINIRI / 3 && baytSay(x.json) > BELGE_SINIRI) {
      SENK.hatali[k] = { oz: ozet(x.json), mesaj: FOTO_COK };
      return false;
    }
    return true;
  });
}
function parcala(l) {
  var p = [], s = null, boy = 0;
  l.forEach(function (x) {
    var b = (x.json || '').length + 300;
    if (!s || s.length >= 200 || boy + b > 3000000) { s = []; boy = 0; p.push(s); }
    s.push(x); boy += b;
  });
  return p;
}
function gonder() {
  var sonuc = { gonderilen: 0, cakisma: 0 };
  var l = gonderilecek(), eksik = l.filter(function (x) { return yansiKol(x.kol)[x.id] !== undefined && !utKol(x.kol)[x.id]; });
  /* Değişecek belgenin sunucudaki sürümü bilinmiyorsa önce o öğrenilir */
  return (eksik.length ? belgeAl(eksik).then(gonderilecek) : Promise.resolve(l)).then(function (l) {
    return parcala(l).reduce(function (p, parca) { return p.then(function () { return parcaGonder(parca, sonuc); }); }, Promise.resolve());
  }).then(function () { return sonuc; });
}
function parcaGonder(parca, sonuc) {
  var n = SENK.nesil, tabanli = false;
  DB._giden = {};
  parca.forEach(function (x) { if (x.json) DB._giden[izAdi(x)] = x.json; if (yansiKol(x.kol)[x.id] !== undefined) tabanli = true; });
  if (tabanli) senkKaydet(true);
  return fsIstek(FS_URL + ':commit', { writes: parca.map(yazmaBelgesi) }).then(function (r) {
    nesilDenetle(n);
    var s = r.writeResults || [];
    gunlukEkle(parca);
    parca.forEach(function (x, i) {
      if (x.json === null) delete yansiKol(x.kol)[x.id]; else yansiKol(x.kol)[x.id] = x.json;
      if ((s[i] || {}).updateTime) utKol(x.kol)[x.id] = s[i].updateTime; else delete utKol(x.kol)[x.id];
      delete (DB._kir || {})[izAdi(x)];
    });
    delete DB._giden;
    sonuc.gonderilen += parca.length; SENK.farkIz = null;
    senkKaydet(true);
  }, function (e) {
    nesilDenetle(n);
    if (e.tur === 'ag' || e.tur === 'sunucu') throw e; /* yazılmış olabilir: _giden durur */
    delete DB._giden;
    if (e.tur === 'cakisma') { sonuc.cakisma += parca.length; return belgeAl(parca); }
    if (e.tur !== 'kayit') throw e;
    if (parca.length === 1) {
      SENK.hatali[izAdi(parca[0])] = { oz: ozet(parca[0].json), mesaj: /exceed|too large|maximum/i.test(e.message) ? FOTO_COK : 'Sunucu bu kaydı kabul etmedi.' };
      return;
    }
    var o = parca.length >> 1;
    return parcaGonder(parca.slice(0, o), sonuc).then(function () { return parcaGonder(parca.slice(o), sonuc); });
  });
}
/* Çakışma kalmayana kadar: gönder → reddedilenleri al ve birleştir → yeniden gönder */
function gonderTamamla(n, toplam) {
  return gonder().then(function (r) {
    toplam = (toplam || 0) + r.gonderilen;
    if (!r.cakisma) return { gonderilen: toplam };
    if (n >= TUR_SINIRI) throw senkHata('Başka telefon da kayıt giriyor, birazdan yeniden denenecek.', 'sunucu');
    return bekle(60 * (n + 1) * (1 + Math.random())).then(function () { return gonderTamamla(n + 1, toplam); });
  });
}
/* Yeni düzen eski uygulamayla yazılamaz: ortak ayarlardaki en az sürüm, bu telefonunkinden büyükse gönderilmez */
function surumDenetle() {
  var en = +DB.ayarlar.enAzSurum || 0;
  if (en && webSurum() && webSurum() < en) throw senkHata('Bu telefondaki sürüm eski. Üstteki “Yenile”ye basın; kayıtlarınız sonra gönderilir.', 'surum');
}
function tur() {
  if (DB._senk !== 2) DB._son = {}; /* bu düzene ilk geçiş: hepsi bir kez yeniden okunur, eski yansı taban olur */
  return cek().then(function () { surumDenetle(); return gonderTamamla(0); }).then(function (r) {
    if (DB._senk !== 2) { DB._senk = 2; DB._senkBas = SENK.okuma; SENK.kaydet = true; }
    return r;
  });
}

/* ---------- İlk giriş ve yedekten yükleme ---------- */
function hepsiniAl() { return bolumleriAl(function () { return ''; }); }
/* Sunucudaki hal taban olur; bu telefondaki fark gönderilir */
function tabaniKur(g) {
  DB._yansi = bosYansi(); DB._ut = {}; SENK.ut = {}; DB._son = {}; DB._kir = {}; SENK.oturmus = {}; SENK.farkIz = null; delete DB._giden;
  KOLLAR.forEach(function (kol) {
    g[kol].belgeler.forEach(function (b) {
      if (kol === 'genel' && b.id !== 'ayar') return;
      utKol(kol)[b.id] = b.ut;
      if (!b.silindi && b.json) yansiKol(kol)[b.id] = b.json;
    });
    sonYaz(g[kol]);
  });
}
function duzenTamam() { DB._ilk = false; DB._tam = false; DB._senk = 2; DB._senkBas = SENK.okuma; IDX = null; SENK.kaydet = true; SENK.degisti = true; SENK.farkIz = null; }
/* Sunucuda kayıt varsa onlar esas, yoksa bu telefondakiler yüklenir. Bitene kadar _ilk durur, yarıda kesilirse baştan yapılır. */
function ilkEsitleme() {
  return hepsiniAl().then(function (g) {
    var dolu = g.daireler.belgeler.some(function (b) { return !b.silindi && b.json; });
    if (!dolu || DB._ilk === 'yukle') {
      DB._ilk = 'yukle';
      tabaniKur(g); senkKaydet(true);
      return gonderTamamla(0).then(function () { duzenTamam(); return 'yuklendi'; });
    }
    var ek = yereldeFazla(g), gb = g.genel.belgeler.filter(function (b) { return b.id === 'ayar' && !b.silindi; })[0], gv = gb && jsonMu(gb.json) || {};
    tabaniKur(g);
    LISTELER.forEach(function (kol) {
      DB[kol] = [];
      g[kol].belgeler.forEach(function (b) { var u = !b.silindi && jsonMu(b.json); if (u) DB[kol].push(u); });
    });
    DB.ayarlar = Object.assign(bosVeri().ayarlar, gv.ayarlar || {}, { bildirimGoruldu: DB.ayarlar.bildirimGoruldu });
    GENEL_ALAN.slice(1).forEach(function (k) { DB[k] = Array.isArray(gv[k]) ? gv[k] : []; });
    if (ek.n) DB._ek = ek; else delete DB._ek;
    duzenTamam(); hatirlatmalariGonder();
    return 'cekildi';
  });
}
/* İlk girişte bu telefonda olup ortak kayıtta hiç bulunmayan (silinmiş de olmayan) kayıtlar */
function yereldeFazla(g) {
  var ek = { n: 0 }, var_ = {}, no = {}, gb = g.genel.belgeler.filter(function (b) { return b.id === 'ayar'; })[0], gv = gb && jsonMu(gb.json) || {};
  LISTELER.forEach(function (kol) { var_[kol] = {}; g[kol].belgeler.forEach(function (b) { var_[kol][b.id] = 1; }); });
  g.daireler.belgeler.forEach(function (b) { var u = !b.silindi && jsonMu(b.json); if (u) no[u.no] = u.id; });
  function kimlikler(l) { var m = {}; (l || []).forEach(function (x) { m[x && x.id || x] = 1; }); return m; }
  ek.daireler = DB.daireler.filter(function (d) { return !var_.daireler[d.id] && !no[d.no]; });
  var yeniDaire = kimlikler(ek.daireler);
  function esle(did) { if (var_.daireler[did] || yeniDaire[did]) return did; var d = daireBul(did); return d && no[d.no] || ''; }
  ['odemeler', 'notlar'].forEach(function (kol) {
    ek[kol] = DB[kol].filter(function (x) { return x && x.id && !var_[kol][x.id] && x.toplu !== 'ilk-yukleme' && (!x.daireId || esle(x.daireId)); })
      .map(function (x) { return x.daireId ? Object.assign({}, x, { daireId: esle(x.daireId) }) : x; });
  });
  [['konaklamalar', 'konSilinen'], ['giderler', 'giderSilinen']].forEach(function (t) {
    var v = Object.assign(kimlikler(gv[t[0]]), kimlikler(gv[t[1]]));
    ek[t[0]] = (DB[t[0]] || []).filter(function (x) { return x && x.id && !v[x.id]; });
  });
  ['daireler', 'odemeler', 'notlar', 'konaklamalar', 'giderler'].forEach(function (k) { ek.n += ek[k].length; });
  return ek;
}
function ekKayitlariEkle() {
  var ek = DB._ek; if (!ek) return;
  ['daireler', 'odemeler', 'notlar', 'konaklamalar', 'giderler'].forEach(function (k) {
    var m = {}; DB[k].forEach(function (x) { m[x.id] = 1; });
    (ek[k] || []).forEach(function (x) { if (!m[x.id]) DB[k].push(x); });
  });
  delete DB._ek; kaydet();
}
/* Yedekten yükleme: ortak kayıt bu telefondakiyle aynı yapılır */
function tamAktar() {
  return hepsiniAl().then(function (g) {
    var gb = g.genel.belgeler.filter(function (b) { return b.id === 'ayar'; })[0], gv = gb && jsonMu(gb.json) || {};
    [['konaklamalar', 'konSilinen'], ['giderler', 'giderSilinen']].forEach(function (t) {
      DB[t[1]] = kimlikBirlesim(DB[t[1]], gv[t[1]]);
      yenidenKimlik(DB[t[0]], DB[t[1]]);
      var m = {}; DB[t[0]].forEach(function (x) { m[x.id] = 1; });
      (gv[t[0]] || []).forEach(function (x) { if (x && x.id && !m[x.id] && DB[t[1]].indexOf(x.id) < 0) DB[t[1]].push(x.id); });
    });
    tabaniKur(g); senkKaydet(true);
    return gonderTamamla(0);
  }).then(function (r) { duzenTamam(); return r; });
}
/* Silinmiş sayılan kimlikle geri gelen kayıt öbür telefonda görünmez; yeni kimlik verilir */
function yenidenKimlik(liste, silinen) {
  var s = {}; (silinen || []).forEach(function (id) { s[id] = 1; });
  (liste || []).forEach(function (x) { if (s[x.id]) x.id = yeniId(); });
}
/* Yedek dosyası yüklenince app.js çağırır */
function yedektenSonra(eski) {
  ['_oturum', '_dustu', '_cihaz', '_tel', '_sonKayit', '_hafta', '_fotoGitti', '_fotoSil'].forEach(function (k) { if (eski[k] !== undefined) DB[k] = eski[k]; });
  DB.konSilinen = kimlikBirlesim(DB.konSilinen, eski.konSilinen); DB.giderSilinen = kimlikBirlesim(DB.giderSilinen, eski.giderSilinen);
  yenidenKimlik(DB.konaklamalar, DB.konSilinen); yenidenKimlik(DB.giderler, DB.giderSilinen);
  SENK.nesil++;
  if (!DB._oturum && !DB._dustu) return null;
  DB._tam = true; DB._yansi = eski._yansi; DB._son = {}; kaydetYerel();
  return DB._oturum ? kilitle(tamAktar) : null;
}

/* ---------- Sıra ve döngü ---------- */
function senkKaydet(hemen) {
  if (SENK.degisti) IDX = null;
  if (hemen || SENK.kaydet || SENK.degisti) { SENK.kaydet = false; kaydetYerel(); }
}
/* Aynı anda tek iş yürür; giriş ve yedek aktarımı da sırasını bekler */
function kilitle(f) {
  SENK.mesgul = true; SENK.isler = (SENK.isler || 0) + 1;
  var p = SENK.kuyruk.then(f);
  function birak(e) {
    senkKaydet();
    if (SENK.degisti) { SENK.degisti = false; hatirlatmalariGonder(); if (typeof senkBittiDenetle === 'function') senkBittiDenetle(); senkCiz(); }
    if (!e && oturum()) try { if (BR.senkZamani) BR.senkZamani(true); } catch (x) { /* yoksay */ }
    if (!e) { SENK.zaman = new Date(); SENK.hata = ''; SENK.hataTur = ''; }
    else if (e.tur !== 'iptal') { SENK.hata = e.message || 'Eşitlenemedi'; SENK.hataTur = e.tur || ''; if (!e.tur && typeof console !== 'undefined') console.error(e); }
    if (oturum() || DB._dustu) bekleyenSay();
    SENK.isler--; SENK.mesgul = SENK.isler > 0;
    senkDurumuGoster();
    if (!SENK.mesgul && SENK.tekrar) { SENK.tekrar = false; setTimeout(function () { esitle('tekrar'); }, 300); }
  }
  SENK.kuyruk = p.then(function () { birak(null); }, birak);
  return SENK.kuyruk.then(function () { return p; });
}
function esitle() {
  if (!senkAcik()) { if (DB._dustu) bekleyenSay(); senkDurumuGoster(); return Promise.resolve(); }
  if (SENK.mesgul) { SENK.tekrar = true; return Promise.resolve(); }
  return kilitle(function () {
    kirliDamgala();
    if (DB._yansi && JSON.stringify(DB._yansi).indexOf('"__sunucu__"') >= 0) DB._tam = true; /* eski sürümde yarım kalmış yedek aktarımı */
    if (DB._tam) return tamAktar();
    if (DB._ilk || !tabanVar()) { DB._ilk = DB._ilk || 'al'; return ilkEsitleme(); }
    return tur();
  }).then(telefonBildir).then(arkaIsler).catch(function () { /* durum göstergede yazar */ });
}
function gonderZamanla() {
  if (!senkAcik() && !DB._dustu) return;
  clearTimeout(SENK.zamanlayici);
  SENK.zamanlayici = setTimeout(function () { esitle('kayit'); }, 1500);
}
/* Başka telefondan gelen kayıt, yazı yazılan kutuyu silmesin: kutudan çıkınca çizilir */
function senkCiz() {
  if (typeof document === 'undefined') return;
  if (YIGIN.length) {
    /* Bilgi sayfası yerinde yenilenir, form olduğu gibi kalır (kaydedilirken birleşir) */
    var g = document.getElementById('sheet-body'), y = g.scrollTop;
    if (!YIGIN[YIGIN.length - 1].onay && !g.querySelector('input,textarea,select')) { sayfaCiz(); g.scrollTop = y; }
    return;
  }
  var a = document.activeElement;
  if (a && a.closest && a.closest('#main') && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) { SENK.cizBekliyor = true; return; }
  SENK.cizBekliyor = false; ciz();
  if (SENK.arada && SENK.arada.ust === 'ana') SENK.arada = null;
}
if (typeof document !== 'undefined') document.addEventListener('focusout', function () { if (SENK.cizBekliyor) setTimeout(senkCiz, 250); });

/* ---------- Değişiklik geçmişi: kim, ne zaman, neyi neye çevirdi ---------- */
/* Gönderilen her kayıt tabanla karşılaştırılır, fark “gecmis” bölümüne ayrıca yazılır. Telefonlara inmez, sayfası açılınca okunur.
   Asıl kaydı bekletmez: yazılamazsa DB._gunluk’ta durur, sonra denenir. */
var FARK_GEC = { id: 1, kim: 1, deg: 1, sonHatirlatma: 1, bildirimDuzeni: 1, olusturma: 1, ortalama: 1 };
function kisaDeger(v) { return v === undefined || v === null || v === '' ? '' : typeof v === 'object' ? '…' : String(v).slice(0, 80); }
function alanFarki(a, y) {
  var l = [], g = {};
  Object.keys(a).concat(Object.keys(y)).forEach(function (k) {
    if (g[k] || FARK_GEC[k] || k.charAt(0) === '_') return; g[k] = 1;
    var e = kisaDeger(a[k]), n = kisaDeger(y[k]);
    if (!ayniMi(a[k], y[k]) && (e !== n || e === '…')) l.push([k, e, n]);
  });
  return l;
}
function kayitFarki(kol, id, a, y) {
  if (kol === 'silinenler') return [];
  if (kol === 'genel') {
    if (!a || !y) return [];
    var l = [], af = alanFarki(a.ayarlar || {}, y.ayarlar || {});
    if (af.length) l.push({ ad: 'Ayarlar', l: af });
    if (!ayniMi(a.komur, y.komur)) l.push({ ad: 'Kömür fiyatı ya da kilosu', l: [] });
    ['konaklamalar', 'giderler'].forEach(function (t) {
      var A = {}, Y = {}; (a[t] || []).forEach(function (x) { A[x.id] = x; }); (y[t] || []).forEach(function (x) { Y[x.id] = x; });
      Object.keys(Object.assign({}, A, Y)).forEach(function (k) { if (!ayniMi(A[k], Y[k])) l = l.concat(kayitFarki(t, k, A[k], Y[k])); });
    });
    return l;
  }
  var x = y || a; if (!x) return [];
  var s = { ad: kayitAdi(kol, id, x), d: kol === 'daireler' ? id : x.daireId || '' };
  if (!a) s.is = 'eklendi'; else if (!y) s.is = 'silindi';
  else { s.l = alanFarki(a, y); if (!s.l.length) return []; }
  return [s];
}
function gunlukEkle(parca) {
  try {
    var l = [];
    if (DB._tam || DB._ilk || parca.length > 40) l = [{ ad: parca.length + ' kayıt birlikte', is: 'gönderildi' }];
    else parca.forEach(function (x) { l = l.concat(kayitFarki(x.kol, x.id, jsonMu(yansiKol(x.kol)[x.id] || 'null'), jsonMu(x.json || 'null'))); });
    if (l.length) DB._gunluk = (DB._gunluk || []).concat([{ id: yeniId(), l: l.slice(0, 40), n: l.length }]).slice(-60);
  } catch (e) { hataYaz(e, 'geçmiş'); }
}
function yanYaz(belgeler) {
  return fsIstek(FS_URL + ':commit', { writes: belgeler.map(function (x) {
    if (x.sil) return { delete: belgeAdi(x.kol, x.id) };
    var b = yazmaBelgesi(x); if (x.yeni) b.currentDocument = { exists: false }; else delete b.currentDocument;
    return b;
  }) });
}
function gunlukGonder() {
  var l = (DB._gunluk || []).slice(0, 50); if (!l.length) return Promise.resolve();
  return yanYaz(l.map(function (x) { return { kol: 'gecmis', id: x.id, json: JSON.stringify({ l: x.l, n: x.n }) }; })).then(function () {
    var g = {}; l.forEach(function (x) { g[x.id] = 1; });
    DB._gunluk = (DB._gunluk || []).filter(function (x) { return !g[x.id]; }); if (!DB._gunluk.length) delete DB._gunluk;
    kaydetYerel();
  });
}
/* ---------- Haftalık kopya: bütün kayıtlar haftada bir ayrı saklanır, son 12 hafta durur ---------- */
var KOPYA_PARCA = 330000;
function haftaNo(gun) { var d = toDate(gun); d.setDate(d.getDate() + 3 - (d.getDay() + 6) % 7); return fromDate(d); }
function haftalikKopya() {
  var h = haftaNo(bugun()); if (DB._hafta === h || !DB.odemeler.length || DB._gunluk) return Promise.resolve();
  var t = JSON.stringify(temizVeri()).replace(/[\ud800-\udfff]/g, function (c) { return '\\u' + c.charCodeAt(0).toString(16); }), n = Math.ceil(t.length / KOPYA_PARCA), l = [], eski = gunEkle(h, -84), i;
  if (n > 9) return Promise.resolve();
  for (i = 0; i < n; i++) l.push({ kol: 'yedek', id: h + '-' + i, json: t.slice(i * KOPYA_PARCA, (i + 1) * KOPYA_PARCA), yeni: true });
  function bitti() { DB._hafta = h; kaydetYerel(); }
  return yanYaz(l).then(function () { bitti(); return yanYaz([0, 1, 2, 3, 4, 5, 6, 7, 8].map(function (k) { return { kol: 'yedek', id: eski + '-' + k, sil: true }; })); },
    function (e) { if (e.tur === 'cakisma') bitti(); else throw e; });
}
/* ---------- Fotoğrafların orta boy kopyası: “fotolar” bölümünde ayrı belge; yalnız bakılınca iner ---------- */
var FOTO_ORTA = 1000;
function fotoAdlari() {
  var l = [];
  DB.daireler.forEach(function (d) { (d.teslimler || []).forEach(function (t) { (t.fotolar || []).forEach(function (f) { l.push(f.ad); }); }); });
  DB.notlar.forEach(function (n) { (n.fotolar || []).forEach(function (f) { l.push(f.ad); }); });
  return l;
}
function fotoEsitle() {
  if (!(BR && BR.fotoOku)) return Promise.resolve();
  var git = DB._fotoGitti || {}, sil = (DB._fotoSil || []).slice(0, 50), n = SENK.nesil;
  var is = sil.length ? yanYaz(sil.map(function (ad) { return { kol: 'fotolar', id: ad, sil: true }; })).then(function () { DB._fotoSil = (DB._fotoSil || []).slice(sil.length); if (!DB._fotoSil.length) delete DB._fotoSil; kaydetYerel(); }) : Promise.resolve();
  var bek = fotoAdlari().filter(function (ad) { return !git[ad] && BR.fotoVar(ad); });
  SENK.foto = { bekleyen: bek.length };
  /* Her eşitlemede en çok üç fotoğraf gider; kalanlar sonrakine */
  return bek.slice(0, 3).reduce(function (p, ad) { return p.then(function () { nesilDenetle(n); return fotoGonder(ad); }); }, is);
}
function fotoGonder(ad) {
  function gitti() { DB._fotoGitti = DB._fotoGitti || {}; DB._fotoGitti[ad] = 1; SENK.foto.bekleyen--; kaydetYerel(); }
  return new Promise(function (coz) {
    var h = BR.fotoOku(ad); if (!h) { coz(''); return; }
    var img = new Image();
    img.onload = function () { try { var t = resimKucult(img, FOTO_ORTA, 0.7); if (t.length > 700000) t = resimKucult(img, 800, 0.5); coz(t); } catch (e) { coz(''); } };
    img.onerror = function () { coz(''); };
    img.src = 'data:image/jpeg;base64,' + h;
  }).then(function (t) {
    if (!t || t.length > 900000) { gitti(); return; }
    return yanYaz([{ kol: 'fotolar', id: ad, json: t }]).then(gitti);
  });
}
/* Başka telefonda çekilen fotoğrafın büyük hali; bir kez iner, sonra bu telefonda durur */
function fotoGetir(ad) {
  return fsIstek(FS_URL + ':batchGet', { documents: [belgeAdi('fotolar', ad)] }).then(function (r) {
    var x = (Array.isArray(r) ? r : []).filter(function (y) { return y.found; })[0], t = x && belgeOku(x.found).json;
    if (!t || !/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(t)) return false;
    FOTO_BELLEK[ad] = t;
    try { if (BR.fotoKaydet(ad, t.split(',')[1])) { DB._fotoGitti = DB._fotoGitti || {}; DB._fotoGitti[ad] = 1; delete FOTO_BELLEK[ad]; kaydetYerel(); } } catch (e) { /* bellekten gösterilir */ }
    return fotoBuyukVar({ ad: ad });
  }, function () { return false; });
}
function arkaIsler() {
  if (!senkAcik() || SENK.hata || DB._ilk || DB._tam) return Promise.resolve();
  var n = SENK.nesil;
  return gunlukGonder().then(function () { nesilDenetle(n); return haftalikKopya(); }).then(function () { nesilDenetle(n); return fotoEsitle(); }).then(null, function () { /* sonra denenir */ });
}
/* En yeniden eskiye; “once” verilirse ondan öncekiler. Haftalık kopyada içerik değil yalnız künye okunur. */
function sondanAl(kol, kac, once, alanlar) {
  var q = { from: [{ collectionId: kol }], orderBy: [{ field: { fieldPath: 'zaman' }, direction: 'DESCENDING' }], limit: kac };
  if (once) q.where = { fieldFilter: { field: { fieldPath: 'zaman' }, op: 'LESS_THAN', value: { timestampValue: once } } };
  if (alanlar) q.select = { fields: alanlar.map(function (a) { return { fieldPath: a }; }) };
  return fsIstek(FS_URL + '/' + FB.kok + ':runQuery', { structuredQuery: q }).then(function (r) {
    return (Array.isArray(r) ? r : []).filter(function (x) { return x.document; }).map(function (x) { return belgeOku(x.document); });
  });
}
function gecmisSayfasi(did) {
  var S1 = { l: null, son: '', bitti: false, hata: '', did: did || '' };
  function al() {
    S1.yuk = true;
    return sondanAl('gecmis', 100, S1.son).then(function (l) {
      S1.l = (S1.l || []).concat(l); S1.yuk = false; S1.hata = ''; if (l.length) S1.son = l[l.length - 1].zaman; S1.bitti = l.length < 100;
    }, function (e) { S1.hata = e.message; S1.yuk = false; }).then(function () { if (YIGIN[YIGIN.length - 1] === S1.sayfa) sayfaCiz(); });
  }
  S1.al = al;
  S1.sayfa = { gecmis: S1,
    baslik: function () { return 'Değişiklik geçmişi'; },
    ciz: function () {
      var h = '<label class="daire-secici' + (S1.did ? ' secili' : '') + '">' + ikon('kisi', 'ds-ik') + '<select data-change="dg-daire" aria-label="Daire seç"><option value="">Tüm değişiklikler</option>' +
        daireler().map(function (d) { return '<option value="' + esc(d.id) + '"' + (S1.did === d.id ? ' selected' : '') + '>Daire ' + esc(d.no) + '</option>'; }).join('') + '</select><span class="ds-ok" aria-hidden="true">▾</span></label>', gun = '', satir = [];
      if (S1.hata) return h + '<p class="note warn">' + esc(S1.hata) + '</p>';
      if (!S1.l) return h + '<p class="note">Yükleniyor…</p>';
      S1.l.forEach(function (b) {
        ((jsonMu(b.json) || {}).l || []).forEach(function (x) {
          if (S1.did && x.d !== S1.did) return;
          var z = new Date(b.zaman), t = fromDate(z), alt = x.is ? 'Kayıt ' + x.is : x.l.map(function (f) {
            var ad = esc(ALAN_ADI[f[0]] || 'Bilgi'); return f[1] === '…' || f[2] === '…' ? ad + ' değişti' : ad + ': ' + esc(degerMetni(f[0], f[1])) + ' → <b>' + esc(degerMetni(f[0], f[2])) + '</b>';
          }).filter(function (m, i, l) { return l.indexOf(m) === i; }).join('<br>');
          if (t !== gun) { if (gun) satir.push('</div></section>'); satir.push('<h3 class="bk-gun">' + esc(gunBasligi(t)) + '</h3><section class="card"><div class="list">'); gun = t; }
          satir.push(bilgiSatiri(esc(x.ad).replace(/ ₺/g, '\u00a0₺'), (alt ? alt + '<br>' : '') + esc(kisaKim(b.kim)) + ' · ' + saatMetni(z)));
        });
      });
      if (gun) satir.push('</div></section>');
      return h + (satir.length ? satir.join('') : bosDurum('fis', 'Kayıtlı değişiklik yok. Bundan sonra yapılanlar burada görünür.')) +
        (S1.bitti ? '' : '<button type="button" class="btn ghost block" data-act="dg-daha">Daha eskileri göster</button>');
    } };
  sayfaAc(S1.sayfa); al();
}
function haftalikSayfasi() {
  var l = null, hata = '', sayfa = {
    baslik: function () { return 'Haftalık kopyalar'; },
    ciz: function () {
      if (hata) return '<p class="note warn">' + esc(hata) + '</p>';
      if (!l) return '<p class="note">Yükleniyor…</p>';
      if (!l.length) return bosDurum('fis', 'Henüz haftalık kopya yok. İlk eşitlemede alınır.');
      return '<p class="note">Bütün kayıtlar haftada bir ayrıca saklanır; son 12 hafta durur. Yüklemeden önce ne ekleneceği gösterilir.</p><section class="card"><div class="list">' + l.map(function (x) {
        return '<div class="row-wrap"><div class="row"><span class="row-main"><span class="row-title">' + esc(tarihAdi(fromDate(new Date(x.zaman)))) + '</span><span class="row-sub">' + esc(kisaKim(x.kim)) + ' telefonundan</span></span></div>' +
          '<button type="button" class="btn small ghost" data-act="hk-ac" data-v="' + esc(x.h) + '" data-n="' + x.n + '">Aç</button></div>';
      }).join('') + '</div></section>';
    } };
  sayfaAc(sayfa);
  sondanAl('yedek', 120, '', ['zaman', 'kim', 'silindi']).then(function (b) {
    var m = {}; b.forEach(function (x) { var h = x.id.slice(0, 10); m[h] = m[h] || { h: h, n: 0, zaman: x.zaman, kim: x.kim }; m[h].n++; });
    l = Object.keys(m).sort().reverse().map(function (h) { return m[h]; });
  }, function (e) { hata = e.message; }).then(function () { if (YIGIN[YIGIN.length - 1] === sayfa) sayfaCiz(); });
}
function haftalikAc(h, n) {
  var ad = []; for (var i = 0; i < n; i++) ad.push(belgeAdi('yedek', h + '-' + i));
  toast('Kopya indiriliyor…');
  fsIstek(FS_URL + ':batchGet', { documents: ad }).then(function (r) {
    var b = (Array.isArray(r) ? r : []).filter(function (x) { return x.found; }).map(function (x) { return belgeOku(x.found); }).sort(function (a, c) { return a.id < c.id ? -1 : 1; });
    if (b.length !== n) throw senkHata('Kopya eksik geldi', 'ag');
    W.onImport(b.map(function (x) { return x.json; }).join(''));
  }).catch(function (e) { toast(e.message); });
}

/* ---------- Telefonlar: hangi telefon hangi sürümde, en son ne zaman eşitledi ---------- */
function telefonBildir() {
  if (!senkAcik() || SENK.hata) return Promise.resolve();
  var z = Date.now(), t = DB._tel || {}, s = webSurum();
  if (t.surum === s && z - t.z < 6 * 3600000 && z >= t.z) return Promise.resolve();
  if (!DB._cihaz) DB._cihaz = 'c' + yeniId();
  var x = { kol: 'telefonlar', id: DB._cihaz, json: JSON.stringify({ kim: oturum().email, surum: s, z: new Date(z).toISOString() }) }, b = yazmaBelgesi(x);
  delete b.currentDocument;
  return fsIstek(FS_URL + ':commit', { writes: [b] }).then(function () { DB._tel = { surum: s, z: z }; kaydetYerel(); }, function () { /* bilgi amaçlı, eşitlemeyi durdurmaz */ });
}
function telefonlariAl() {
  return sorgu('telefonlar', '').then(function (s) {
    SENK.telefonlar = s.belgeler.filter(function (b) { return !b.silindi; }).map(function (b) { return Object.assign({ id: b.id, zaman: b.zaman }, jsonMu(b.json)); })
      .sort(function (a, b) { return a.zaman < b.zaman ? 1 : -1; });
    return SENK.telefonlar;
  });
}

/* ---------- Kişi adları ---------- */
/* İşlemi yapanın e‑postası yerine adı görünür (depo herkese açık: e‑postalar değil, parmak izleri yazılı) */
var KISI_ADLARI = { '18m771t': 'Umut', '1x526px': 'Umut', '16e1x7u': 'Murat', '4ch6hl': 'Ömer' };
function epostaIzi(e) {
  e = String(e || '').trim().toLowerCase();
  var x = 5381;
  for (var i = 0; i < e.length; i++) x = ((x * 33) ^ e.charCodeAt(i)) >>> 0;
  return x.toString(36);
}
function kisaKim(e) {
  if (!e) return '';
  var ad = (DB.ayarlar.kisiler || {})[e] || KISI_ADLARI[epostaIzi(e)];
  return ad || e.split('@')[0];
}

/* ---------- Görünüm: üst banttaki işaret ve “Ortak kayıt” sayfası ---------- */
var BULUT = 'M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96z';
Object.assign(IK, {
  bulutOnay: BULUT + 'M10 17l-3.5-3.5 1.41-1.41L10 14.17 15.18 9l1.41 1.41L10 17z',
  bulutGonder: BULUT + 'M14 13v4h-4v-4H7l5-5 5 5h-3z',
  bulutUyari: BULUT + 'M11 8h2v5.5h-2V8zm0 7h2v2h-2v-2z',
  bulutKapali: 'M19.35 10.04C18.67 6.59 15.64 4 12 4c-1.48 0-2.85.43-4.01 1.17l1.46 1.46C10.21 6.23 11.08 6 12 6c3.04 0 5.5 2.46 5.5 5.5v.5H19c1.66 0 3 1.34 3 3 0 1.13-.64 2.11-1.56 2.62l1.45 1.45C23.16 18.16 24 16.68 24 15c0-2.64-2.05-4.78-4.65-4.96zM3 5.27l2.75 2.74C2.56 8.15 0 10.77 0 14c0 3.31 2.69 6 6 6h11.73l2 2L21 20.73 4.27 4 3 5.27zM7.73 10l8 8H6c-2.21 0-4-1.79-4-4s1.79-4 4-4h1.73z'
});
function saatMetni(t) { return pad(t.getHours()) + ':' + pad(t.getMinutes()); }
function anMetni(z) { var t = new Date(z); return gunBasligi(fromDate(t)).split(',')[0] + ' ' + saatMetni(t); }
/* Ortak kaydın şu anki hali; hiç giriş yapılmamış telefonda boş */
function senkHal() {
  var n = SENK.bekleyen, h = Object.keys(SENK.hatali).length;
  if (!oturum()) {
    return DB._dustu ? { kod: 'hata', ik: 'bulutKapali', baslik: 'Oturum kapandı', metin: 'Yeniden giriş yapın.' + (n ? ' ' + n + ' kayıt girişten sonra gönderilecek.' : ' Kayıtlar bu telefonda duruyor.') } : null;
  }
  if (SENK.hata && SENK.hataTur !== 'ag') return { kod: 'hata', ik: 'bulutUyari', baslik: 'Eşitlenemedi', metin: SENK.hata + (n ? ' ' + n + ' kayıt bekliyor.' : '') };
  if (SENK.hata) {
    return { kod: n ? 'bekliyor' : 'bos', ik: 'bulutKapali', baslik: 'İnternet yok',
      metin: n ? n + ' kayıt bekliyor, bağlanınca kendiliğinden gidecek.' : 'Bağlanınca kendiliğinden eşitlenecek.' };
  }
  if (DB._ilk) return { kod: 'bos', ik: 'bulutGonder', baslik: 'Ortak kayıtlar alınıyor', metin: '' };
  if (h) return { kod: 'hata', ik: 'bulutUyari', baslik: h + ' kayıt gönderilemedi', metin: 'Öbür kayıtlar eşitlendi.' };
  if (n) return { kod: 'bos', ik: 'bulutGonder', baslik: n + ' kayıt gönderiliyor', metin: '' };
  if (DB._ek) return { kod: 'dikkat', ik: 'bulutUyari', baslik: DB._ek.n + ' kayıt yalnız bu telefonda', metin: 'Ortak kayda eklensin mi?' };
  if (yeniCakisma().length) return { kod: 'dikkat', ik: 'bulutUyari', baslik: 'Aynı bilgi iki telefonda değişti', metin: 'Hangisinin kaldığına bakın.' };
  if (Object.keys(DB._eskiYazan || {}).length) return { kod: 'dikkat', ik: 'bulutUyari', baslik: 'Güncellenmemiş telefon var', metin: 'O telefonda “Yenile”ye basılmalı.' };
  if (!SENK.zaman) return { kod: 'bos', ik: 'bulutGonder', baslik: 'Eşitleniyor…', metin: '' };
  return { kod: 'tamam', ik: 'bulutOnay', baslik: 'Eşitlendi', metin: 'Son eşitleme ' + saatMetni(SENK.zaman) };
}
function yeniCakisma() { return (DB._cakisma || []).filter(function (x) { return x.z > (DB._cakGor || 0); }); }
function senkDurumHtml() {
  var h = senkHal(); if (!h) return '';
  return '<span class="senk-satir s-' + h.kod + '">' + ikon(h.ik) + '<span><b>' + esc(h.baslik) + '</b>' + (h.metin ? '<small>' + esc(h.metin) + '</small>' : '') + '</span></span>';
}
function senkDurumuGoster() {
  if (typeof document === 'undefined') return;
  var b = document.getElementById('senk-isaret'), h = senkHal(), el;
  if (b) {
    b.hidden = !h;
    if (h) { b.className = 'senk-isaret s-' + h.kod; b.innerHTML = ikon(h.ik); b.setAttribute('aria-label', 'Ortak kayıt: ' + h.baslik); }
  }
  if ((el = document.getElementById('senk-durum'))) el.innerHTML = senkDurumHtml();
  if ((el = document.getElementById('ay-senk'))) { var hs = senkHal(); el.textContent = hs ? hs.baslik : ''; }
  if ((el = document.getElementById('senk-govde'))) el.innerHTML = resimli(senkSayfaHtml());
}
var ALAN_ADI = { kira: 'Kira', telefon: 'Telefon', kiraci: 'Kiracı adı', girisTarihi: 'Giriş tarihi', baslangic: 'Başlangıç ayı', odemeGunu: 'Ödeme günü', petek: 'Petek sayısı', elkAbone: 'Elektrik abone no', suAbone: 'Su abone no',
  depozito: 'Depozito', depozitoDurum: 'Depozito durumu', aidatYaz: 'Aidat', aidatKis: 'Kış aidatı', yaz: 'Aidat', kis: 'Kış aidatı', tutar: 'Tutar', tarih: 'Tarih', donem: 'Ay', sekil: 'Ödeme şekli', durum: 'Durum', metin: 'Açıklama',
  aciklama: 'Açıklama', ucret: 'Günlük ücret', cikti: 'Çıkış günü', cikis: 'Çıkış', giris: 'Giriş günü', saat: 'Bildirim saati', tonFiyati: 'Kömür ton fiyatı', tufe: 'TÜFE oranı', ilanTel: 'İlan telefonu', yeni: 'Yeni kira', no: 'Daire no',
  kiraArtislari: 'Kira artışı', eskiKiracilar: 'Eski kiracılar', teslimler: 'Teslim kaydı', fotolar: 'Fotoğraf', odemeler: 'Ödeme', alinan: 'Alınan', ayKira: 'Ay kirası', bos: 'Boş daire', bosBas: 'Boşaldığı tarih', not: 'Not', kiraciNot: 'Kiracı notu',
  daireId: 'Daire', daire: 'Daire', ad: 'Ad', tel: 'Telefon', tur: 'Tür', kat: 'Tür', aidat: 'Aidat', aidatGecmis: 'Aidat geçmişi', ortak: 'Kiraya verilmiyor', artisYok: 'Artış yok', artisBildirim: 'Artış mesajı', yapildiTarih: 'Yapıldığı tarih', depozitoAlindi: 'Depozito alındı', iban: 'IBAN', sozlesmeBas: 'Sözleşme başlangıcı', sozlesmeBit: 'Sözleşme bitişi', giderSilinen: 'Gider' };
var PARA_ALANI = { kira: 1, depozito: 1, aidatYaz: 1, aidatKis: 1, yaz: 1, kis: 1, tutar: 1, ucret: 1, tonFiyati: 1, yeni: 1, eski: 1 };
function degerMetni(alan, v) {
  if (v === '' || v === 'null') return 'boş';
  if (PARA_ALANI[alan] && isFinite(+v)) return TL(v);
  if (alan === 'kat') { var gk = GIDER_KAT.filter(function (x) { return x[0] === v; })[0]; return gk ? gk[1] : v; }
  if (alan === 'tur' && TUR[v]) return TUR[v];
  if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return tarihAdi(v);
  if (/^\d{4}-\d{2}$/.test(v)) return ayAdi(v);
  return { 'true': 'evet', 'false': 'hayır', alindi: 'alındı', alinmadi: 'alınmadı', bekliyor: 'bekliyor', yapildi: 'yapıldı' }[v] || v;
}
function kayitAdi(kol, id, o) {
  if (kol === 'genel') return o && o.daire ? 'Günlük · Daire ' + o.daire : 'Ayarlar, kömür, gider ve Günlük';
  var x = o || (DB[kol] || []).filter(function (r) { return r.id === id; })[0];
  if (!x) return 'Silinmiş kayıt';
  if (kol === 'daireler') return daireAdi(x);
  if (kol === 'odemeler') return (daireBul(x.daireId) ? daireAdi(daireBul(x.daireId)) : 'Daire') + ' · ' + odemeAdi(x) + ' · ' + TL(x.tutar);
  if (kol === 'notlar') return (x.daireId && daireBul(x.daireId) ? daireAdi(daireBul(x.daireId)) + ' · ' : '') + String(x.metin || 'Arıza').slice(0, 60);
  if (kol === 'konaklamalar') return 'Günlük · Daire ' + x.daire + ' · ' + (x.ad || 'Misafir') + ' · ' + tarihAdi(x.giris, false);
  if (kol === 'giderler') return 'Gider · ' + TL(x.tutar) + ' · ' + tarihAdi(x.tarih, false);
  return 'Silinen ödeme';
}
function odemeAdi(o) {
  if (o.tur === 'kira' || o.tur === 'aidat') return (o.donem ? ayAdi(o.donem) + ' ' : '') + (o.tur === 'kira' ? 'kirası' : 'aidatı');
  return o.tur === 'komur' ? 'kömür' : o.aciklama || 'ödeme';
}
function bilgiSatiri(ust, alt, son) {
  return '<div class="row-wrap"><div class="row"><span class="row-main"><span class="row-title sar">' + ust + '</span>' + (alt ? '<span class="row-sub">' + alt + '</span>' : '') + '</span>' + (son ? '<span class="row-end">' + son + '</span>' : '') + '</div></div>';
}
function senkSayfaHtml() {
  var h = senkHal(), s = '';
  if (!h) return '<section class="card"><p class="note">Bu telefonda ortak kullanım kapalı.</p><button type="button" class="btn block" data-act="senk-git">Giriş yap</button></section>';
  s += '<section class="card">' + senkDurumHtml() + (oturum()
    ? '<button type="button" class="btn ghost block" data-act="senk-simdi">Şimdi eşitle</button>'
    : '<button type="button" class="btn block" data-act="senk-git">Giriş yap</button>') + '</section>';
  if (DB._ek) {
    var satir = [];
    ['daireler', 'odemeler', 'notlar', 'konaklamalar', 'giderler'].forEach(function (k) { (DB._ek[k] || []).forEach(function (x) { satir.push(bilgiSatiri(esc(kayitAdi(k, x.id, x)), x.tarih ? esc(tarihAdi(x.tarih)) : '')); }); });
    s += '<section class="card">' + baslik('uyari', 'Yalnız bu telefonda') + '<p class="note">Bu kayıtlar girişten önce bu telefona yazılmış, ortak kayıtta yok.</p>' +
      '<div class="list">' + satir.slice(0, 30).join('') + '</div>' + (satir.length > 30 ? '<p class="note">ve ' + (satir.length - 30) + ' kayıt daha</p>' : '') +
      '<div class="actions"><button type="button" class="btn ghost" data-act="ek-birak">Ekleme</button><button type="button" class="btn" data-act="ek-ekle">Ortak kayda ekle</button></div></section>';
  }
  var hk = Object.keys(SENK.hatali);
  if (hk.length) {
    s += '<section class="card">' + baslik('uyari', 'Gönderilemeyen') + '<div class="list">' + hk.map(function (k) {
      var p = k.split('/'); return bilgiSatiri(esc(kayitAdi(p[0], p[1])), esc(SENK.hatali[k].mesaj));
    }).join('') + '</div></section>';
  }
  var eski = DB._eskiYazan || {}, ek = Object.keys(eski), tel = SENK.telefonlar || [];
  if (oturum() && (tel.length || ek.length)) {
    var son = tel.reduce(function (m, t) { return Math.max(m, +t.surum || 0); }, webSurum());
    s += '<section class="card">' + baslik('kisi', 'Telefonlar') + '<div class="list">' +
      ek.map(function (e) { return bilgiSatiri(esc(kisaKim(e)), 'Eski sürümle kayıt gönderdi · ' + esc(anMetni(eski[e])) + '. O telefonda “Yenile”ye basın.', '<span class="chip gecikti">Eski</span>'); }).join('') +
      tel.map(function (t) {
        return bilgiSatiri(esc(kisaKim(t.kim)) + (t.id === DB._cihaz ? ' <small class="soluk">bu telefon</small>' : ''), 'ekran ' + esc(t.surum) + ' · ' + esc(anMetni(t.id === DB._cihaz && SENK.zaman || t.zaman)),
          +t.surum < son ? '<span class="chip kismi">Eski</span>' : '<span class="chip odendi">Güncel</span>');
      }).join('') + '</div></section>';
  }
  var c = (DB._cakisma || []).slice().reverse();
  if (c.length) {
    s += '<section class="card">' + baslik('bilgi', 'İki telefonda değişen') + '<p class="note">Aynı bilgi iki telefonda farklı yazılınca son yazılan kalır.</p><div class="list">' + c.slice(0, 20).map(function (x) {
      return bilgiSatiri(esc(kayitAdi(x.kol, x.id, x.kol === 'genel' ? x : null)) + ' · ' + esc(ALAN_ADI[x.alan] || 'Bilgi'),
        'Kalan: <b>' + esc(degerMetni(x.alan, x.kalan)) + '</b> · Yazılmayan: ' + esc(degerMetni(x.alan, x.giden)) + ' · ' + esc(anMetni(x.z)));
    }).join('') + '</div></section>';
  }
  if (oturum()) s += '<section class="card"><button type="button" class="btn ghost block" data-act="dg-ac">Değişiklik geçmişi</button><button type="button" class="btn ghost block" data-act="hk-liste">Haftalık kopyalar</button></section>' +
    '<button type="button" class="link orta" data-act="senk-cikis">Bu telefonda çıkış yap</button><button type="button" class="link orta" data-act="senk-sil">Çık ve bu telefondaki kayıtları sil</button>';
  return s;
}
function senkSayfasi() {
  sayfaAc({
    baslik: function () { return 'Ortak kayıt'; },
    ciz: function () { return '<div class="senk-govde" id="senk-govde">' + senkSayfaHtml() + '</div>'; },
    hazir: function () { if (senkAcik()) telefonlariAl().then(senkDurumuGoster, function () { /* internet yok */ }); }
  });
  /* Sayfa görüldü: aynı uyarı üst bantta bir daha çıkmaz */
  if (yeniCakisma().length) { DB._cakGor = Date.now(); kaydetYerel(); }
}
DEGISIM['dg-daire'] = function (el) { var y = YIGIN[YIGIN.length - 1]; if (y && y.gecmis) { y.gecmis.did = el.value; sayfaCiz(); } };
Object.assign(EYLEM, {
  'dg-ac': function (el) { gecmisSayfasi(el.dataset.id); },
  'dg-daha': function () { var y = YIGIN[YIGIN.length - 1]; if (y && y.gecmis && !y.gecmis.yuk) y.gecmis.al(); },
  'hk-liste': function () { haftalikSayfasi(); },
  'hk-ac': function (el) { haftalikAc(el.dataset.v, +el.dataset.n); },
  'senk-sayfa': function () { senkSayfasi(); },
  'senk-git': function () { YIGIN = []; sayfaCiz(); S.tab = 'ayarlar'; ciz(); window.scrollTo(0, 0); },
  'senk-simdi': function () {
    SENK.hatali = {}; toast('Eşitleniyor…');
    kilitle(function () { return senkAcik() ? null : Promise.reject(senkHata('Giriş yapılmamış', 'oturum')); }).then(function () { return esitle('elle'); }).then(function () {
      toast(SENK.hata || (Object.keys(SENK.hatali).length ? 'Gönderilemeyen kayıt var' : 'Eşitlendi')); if (!YIGIN.length || ustAyar()) ciz();
    }, function (e) { toast(e.message); });
  },
  'ek-ekle': function () { var n = DB._ek ? DB._ek.n : 0; ekKayitlariEkle(); yenile(); toast(n + ' kayıt ortak kayda eklendi'); },
  'ek-birak': function () {
    onayla('Bu ' + (DB._ek ? DB._ek.n : 0) + ' kayıt eklenmeyecek ve bu telefondan da silinecek.', 'Ekleme', function () { delete DB._ek; kaydetYerel(); YIGIN.pop(); sayfaCiz(); ciz(); senkDurumuGoster(); toast('Kayıtlar eklenmedi'); });
  }
});
/* Eşitlemeden sonra: iki telefondan aynı ödeme girilmişse haber verir */
var CIFT_SON = null;
function senkBittiDenetle() {
  var l = ciftOdemeler().map(function (c) { return c[0].id; }).sort().join();
  if (CIFT_SON !== null && l && l !== CIFT_SON) toast('Aynı ödeme iki telefondan girilmiş olabilir, Özet’te görün');
  CIFT_SON = l;
}

setInterval(function () {
  if (senkAcik() && !(typeof document !== 'undefined' && document.hidden)) esitle('periyot');
}, 30000);
