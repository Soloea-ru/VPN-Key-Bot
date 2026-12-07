(function () {
  "use strict";

  var tg = window.Telegram && window.Telegram.WebApp;
  var api = window.vpnMiniAppApi;
  var state = {
    me: null,
    device: null,
    conf: "",
    filename: "amneziawg.conf",
    screen: "pending",
    pending: [],
    traffic: null,
    chart: null,
    error: "",
  };

  function el(tag, attrs, text) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        if (key === "className") node.className = attrs[key];
        else if (key === "hidden") node.hidden = !!attrs[key];
        else if (key === "type") node.type = attrs[key];
        else node.setAttribute(key, attrs[key]);
      });
    }
    if (text != null && text !== "") node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function setHead(title, sub) {
    document.getElementById("head-title").textContent = title;
    document.getElementById("head-sub").textContent = sub;
  }

  function setCta(label, className, onClick) {
    var wrap = document.getElementById("cta");
    clear(wrap);
    if (!label) return;
    var btn = el("button", { className: "wide " + (className || "ok"), type: "button" }, label);
    btn.addEventListener("click", onClick);
    wrap.appendChild(btn);
  }

  function drawQr(canvas, text) {
    if (typeof qrcode !== "function" || !text) return;
    var qr = qrcode(0, "M");
    qr.addData(text);
    qr.make();
    var n = qr.getModuleCount();
    var quiet = 4;
    var scale = Math.max(2, Math.floor(148 / (n + quiet * 2)));
    var size = (n + quiet * 2) * scale;
    canvas.width = size;
    canvas.height = size;
    var ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, size, size);
    ctx.fillStyle = "#000000";
    var r;
    var c;
    for (r = 0; r < n; r += 1) {
      for (c = 0; c < n; c += 1) {
        if (qr.isDark(r, c)) {
          ctx.fillRect((c + quiet) * scale, (r + quiet) * scale, scale, scale);
        }
      }
    }
  }

  function downloadConf(filename, conf) {
    var blob = new Blob([conf], { type: "text/plain;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = el("a", { href: url, download: filename || "amneziawg.conf" });
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  function formatBytes(n) {
    var v = Number(n) || 0;
    if (v >= 1073741824) return (v / 1073741824).toFixed(1) + " ГБ";
    if (v >= 1048576) return (v / 1048576).toFixed(0) + " МБ";
    if (v >= 1024) return (v / 1024).toFixed(0) + " КБ";
    return v + " Б";
  }

  function statusOf(err) {
    return (err && err.status) || 0;
  }

  function renderPending() {
    setHead("AmneziaWG", "Mini App · пропуск");
    var body = document.getElementById("body");
    clear(body);
    body.appendChild(el("span", { className: "stamp wait" }, "Заявка отправлена"));
    var hero = el("div", { className: "hero" });
    hero.appendChild(document.createTextNode("Доступ"));
    hero.appendChild(el("br"));
    hero.appendChild(document.createTextNode("по заявке"));
    body.appendChild(hero);
    body.appendChild(el("p", { className: "note" },
      "Это закрытый пропуск в AmneziaWG. Кнопки «получить ключ» нет, пока администратор не откроет доступ."));
    var mark = el("div", { className: "wait-mark" });
    mark.appendChild(document.createTextNode("ждём"));
    mark.appendChild(el("br"));
    mark.appendChild(document.createTextNode("решения"));
    body.appendChild(mark);
    body.appendChild(el("p", { className: "note" },
      "Алексей получит заявку. Повторный вход вторую заявку не создаёт."));
    setCta("Понятно", "ghost", function () {
      if (tg && tg.close) tg.close();
    });
  }

  function renderDenied() {
    setHead("AmneziaWG", "Mini App · пропуск");
    var body = document.getElementById("body");
    clear(body);
    var revoked = state.me && state.me.status === "revoked";
    body.appendChild(el("span", { className: "stamp deny" }, revoked ? "Отозвано" : "Отказано"));
    body.appendChild(el("div", { className: "hero" }, "Доступ закрыт"));
    var msg = revoked
      ? "Доступ отозван. Ключ на устройстве больше не работает."
      : (state.me && state.me.denied_cooldown
        ? "Короткий отказ. Повторная заявка после кулдауна 24 ч."
        : "Короткий отказ. Подайте заявку позже.");
    body.appendChild(el("p", { className: "note" }, msg));
    setCta("Понятно", "ghost", function () {
      if (tg && tg.close) tg.close();
    });
  }

  function renderNeedTelegram() {
    setHead("AmneziaWG", "Mini App · пропуск");
    var body = document.getElementById("body");
    clear(body);
    body.appendChild(el("span", { className: "stamp wait" }, "Нет initData"));
    body.appendChild(el("div", { className: "hero" }, "Откройте из Telegram"));
    body.appendChild(el("p", { className: "note" },
      "Пропуск работает только как Mini App. Личность берётся из HMAC initData, не из ссылки."));
    setCta("", "", null);
  }

  function renderPass() {
    setHead("Ваш пропуск", "одно устройство");
    var body = document.getElementById("body");
    clear(body);
    body.appendChild(el("span", { className: "stamp" }, "Доступ открыт"));
    body.appendChild(el("p", { className: "note" },
      "Один конфиг — одно устройство. Не копируйте файл на другой телефон."));

    if (!state.device) {
      body.appendChild(el("p", { className: "note" },
        "Ключа ещё нет. Выпустите единственный пир AmneziaWG — QR и файл появятся здесь."));
      setCta("Выпустить ключ", "ok", function () {
        api.issue().then(function (data) {
          state.conf = data.conf || "";
          state.filename = data.filename || "amneziawg.conf";
          state.device = { filename: state.filename };
          show("pass");
        }).catch(function (err) {
          state.error = statusOf(err) === 409
            ? "Уже есть ключ на одно устройство. Перевыпустите или отзовите текущий."
            : "Не удалось выпустить ключ.";
          show("pass");
        });
      });
      if (state.error) {
        body.appendChild(el("p", { className: "note" }, state.error));
        state.error = "";
      }
      return;
    }

    var qrWrap = el("div", { className: "qr-wrap" });
    var canvas = el("canvas", { id: "qr-canvas", width: "148", height: "148" });
    qrWrap.appendChild(canvas);
    qrWrap.appendChild(el("div", { className: "qr-cap" }, "QR = native .conf, не vpn://"));
    body.appendChild(qrWrap);
    if (state.conf) drawQr(canvas, state.conf);

    var file = el("div", { className: "file" });
    file.appendChild(el("div", { className: "ext" }, "CONF"));
    var meta = el("div");
    meta.appendChild(el("b", null, state.filename || "amneziawg.conf"));
    meta.appendChild(el("div", { className: "note" }, "Поделиться → AmneziaWG"));
    file.appendChild(meta);
    body.appendChild(file);

    var steps = el("ol", { className: "steps" });
    var s1 = el("li");
    s1.textContent = "iOS: Add a tunnel → Create from QR code, или Share .conf → AmneziaWG.";
    var s2 = el("li");
    s2.textContent = "Android: + → Scan QR code, или + → Import from file or archive.";
    var s3 = el("li");
    s3.textContent = "Приложение: AmneziaWG в App Store / Google Play (org.amnezia.awg).";
    steps.appendChild(s1);
    steps.appendChild(s2);
    steps.appendChild(s3);
    body.appendChild(steps);

    var reissue = el("button", { className: "wide ghost", type: "button" }, "Перевыпустить");
    reissue.addEventListener("click", function () {
      api.reissue().then(function (data) {
        state.conf = data.conf || "";
        state.filename = data.filename || state.filename;
        show("pass");
      }).catch(function () {
        state.error = "Перевыпуск не удался.";
        show("pass");
      });
    });
    var revoke = el("button", { className: "wide no", type: "button" }, "Отозвать ключ");
    revoke.addEventListener("click", function () {
      api.revoke().then(function () {
        state.device = null;
        state.conf = "";
        show("pass");
      }).catch(function () {
        state.error = "Не удалось отозвать ключ.";
        show("pass");
      });
    });
    body.appendChild(reissue);
    body.appendChild(revoke);
    if (state.error) {
      body.appendChild(el("p", { className: "note" }, state.error));
      state.error = "";
    }
    setCta("Скачать .conf", "ok", function () {
      downloadConf(state.filename, state.conf);
    });
  }

  function renderRequests() {
    setHead("Заявки", "только вам");
    var body = document.getElementById("body");
    clear(body);
    body.appendChild(el("p", { className: "note" },
      "Одна карточка — один человек. Без таблицы id."));
    if (state.error) {
      body.appendChild(el("p", { className: "note" }, state.error));
      state.error = "";
    }
    if (!state.pending.length) {
      body.appendChild(el("div", { className: "empty" }, "Нет заявок."));
      setCta("", "", null);
      return;
    }
    var user = state.pending[0];
    var card = el("div", { className: "person" });
    card.appendChild(el("div", { className: "name" }, user.first_name || "без имени"));
    card.appendChild(el("p", { className: "tid" }, String(user.telegram_id)));
    card.appendChild(el("p", null,
      "Просит ключ на одно устройство. После одобрения получит QR и файл .conf."));
    body.appendChild(card);
    var ok = el("button", { className: "wide ok", type: "button" }, "Одобрить доступ");
    var no = el("button", { className: "wide no", type: "button" }, "Отклонить");
    ok.addEventListener("click", function () {
      api.adminApprove(user.telegram_id).then(loadAdmin).catch(function () {
        state.error = "Не удалось одобрить.";
        show("requests");
      });
    });
    no.addEventListener("click", function () {
      api.adminDeny(user.telegram_id).then(loadAdmin).catch(function () {
        state.error = "Не удалось отклонить.";
        show("requests");
      });
    });
    body.appendChild(ok);
    body.appendChild(no);
    setCta("Одобрить " + (user.first_name || "заявку"), "ok", function () {
      ok.click();
    });
  }

  function renderUsage() {
    setHead("Использование", "сутки, без квоты");
    var body = document.getElementById("body");
    clear(body);
    var traffic = state.traffic || {
      totals: { rx_delta: 0, tx_delta: 0 },
      series: [],
      users: [],
      operator: [],
    };
    var totals = traffic.totals || {};
    var kpi = el("div", { className: "kpi" });
    var down = el("div");
    down.appendChild(el("strong", null, formatBytes(totals.rx_delta)));
    down.appendChild(document.createTextNode("всего ↓ приём"));
    var up = el("div");
    up.appendChild(el("strong", null, formatBytes(totals.tx_delta)));
    up.appendChild(document.createTextNode("всего ↑ отдача"));
    kpi.appendChild(down);
    kpi.appendChild(up);
    body.appendChild(kpi);
    body.appendChild(el("p", { className: "note" },
      "Суммарный трафик awg0 за 24 часа. Дельты счётчиков, не абсолют."));
    var box = el("div", { className: "chart-box" });
    var canvas = el("canvas", { id: "usage-chart" });
    box.appendChild(canvas);
    body.appendChild(box);
    var rows = [];
    (traffic.users || []).forEach(function (row) {
      rows.push({
        name: String(row.telegram_id),
        bytes: (row.rx_delta || 0) + (row.tx_delta || 0),
      });
    });
    (traffic.operator || []).forEach(function (row) {
      rows.push({
        name: row.label || "operator",
        bytes: (row.rx_delta || 0) + (row.tx_delta || 0),
      });
    });
    rows.forEach(function (row) {
      var line = el("div", { className: "row" });
      line.appendChild(el("span", null, row.name));
      line.appendChild(el("span", null, formatBytes(row.bytes)));
      body.appendChild(line);
    });
    if (!rows.length) {
      body.appendChild(el("p", { className: "note" },
        "Пока нет сэмплов. Квот нет — только графики."));
    }
    body.appendChild(el("p", { className: "note" },
      "Пользователь этот экран не видит. Квот нет — только графики."));
    setCta("", "", null);
    drawChart(canvas, traffic.series || []);
  }

  function drawChart(canvas, series) {
    if (typeof Chart !== "function") return;
    if (state.chart) {
      state.chart.destroy();
      state.chart = null;
    }
    state.chart = new Chart(canvas, {
      type: "bar",
      data: {
        labels: series.map(function (_p, i) { return String(i); }),
        datasets: [
          {
            label: "приём",
            data: series.map(function (p) { return p.rx_delta || p.rx || 0; }),
            backgroundColor: "#3f7a4a",
          },
          {
            label: "отдача",
            data: series.map(function (p) { return p.tx_delta || p.tx || 0; }),
            backgroundColor: "#c5d9c4",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { display: false, stacked: true },
          y: { display: false, stacked: true, beginAtZero: true },
        },
      },
    });
  }

  function renderAdminNav() {
    var nav = document.getElementById("admin-nav");
    if (!state.me || !state.me.is_admin) {
      nav.hidden = true;
      clear(nav);
      return;
    }
    nav.hidden = false;
    clear(nav);
    [
      ["requests", "Заявки"],
      ["pass", "Пропуск"],
      ["usage", "Использование"],
    ].forEach(function (pair) {
      var btn = el("button", { type: "button", className: state.screen === pair[0] ? "on" : "" }, pair[1]);
      btn.addEventListener("click", function () {
        show(pair[0]);
      });
      nav.appendChild(btn);
    });
  }

  function show(name) {
    state.screen = name;
    renderAdminNav();
    if (name === "pending") return renderPending();
    if (name === "denied") return renderDenied();
    if (name === "telegram") return renderNeedTelegram();
    if (name === "requests") return renderRequests();
    if (name === "usage") {
      if (!state.traffic) {
        api.adminTraffic().then(function (data) {
          state.traffic = data;
          renderAdminNav();
          renderUsage();
        }).catch(function () {
          show("pass");
        });
        return;
      }
      return renderUsage();
    }
    return renderPass();
  }

  function loadPass() {
    return api.devices().then(function (data) {
      state.device = data.device || null;
      if (!state.device) {
        show("pass");
        return;
      }
      return api.conf().then(function (conf) {
        state.conf = conf.conf || "";
        state.filename = conf.filename || "amneziawg.conf";
        show("pass");
      }).catch(function () {
        show("pass");
      });
    }).catch(function (err) {
      if (statusOf(err) === 403) {
        show(state.me && (state.me.status === "denied" || state.me.status === "revoked")
          ? "denied"
          : "pending");
        return;
      }
      show("pass");
    });
  }

  function loadAdmin() {
    return api.adminPending().then(function (data) {
      state.pending = (data && data.requests) || [];
      if (state.screen === "usage") return show("usage");
      if (state.screen === "pass") return loadPass();
      show("requests");
    });
  }

  function boot() {
    if (tg && tg.expand) tg.expand();
    if (tg && tg.ready) tg.ready();
    if (!api || !api.initData()) {
      show("telegram");
      return;
    }
    api.me().then(function (me) {
      state.me = me;
      if (me.is_admin) {
        state.screen = "requests";
        loadAdmin();
        return;
      }
      if (me.status === "approved") {
        loadPass();
        return;
      }
      if (me.status === "denied" || me.status === "revoked") {
        show("denied");
        return;
      }
      show("pending");
    }).catch(function () {
      show("telegram");
    });
  }

  window.PocketPass = { show: show, drawQr: drawQr };
  document.addEventListener("DOMContentLoaded", boot);
})();
