/**
 * HMAC-клиент Mini App. Личность только из Telegram.WebApp.initData.
 * Не читать id из query / fragment / localStorage. Не подставлять запасной id.
 */
(function (root) {
  "use strict";

  function initData() {
    var tg = root.Telegram && root.Telegram.WebApp;
    return (tg && tg.initData) || "";
  }

  function api(path, options) {
    options = options || {};
    var headers = Object.assign(
      {
        Accept: "application/json",
        "X-Telegram-Init-Data": initData(),
      },
      options.headers || {}
    );
    if (options.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    return fetch(path, {
      method: options.method || "GET",
      headers: headers,
      body: options.body || undefined,
      credentials: "same-origin",
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var error = new Error("api_error");
          error.status = response.status;
          error.body = data;
          throw error;
        }
        return data;
      });
    });
  }

  root.vpnMiniAppApi = {
    initData: initData,
    api: api,
    me: function () {
      return api("/api/me");
    },
    devices: function () {
      return api("/api/devices");
    },
    issue: function () {
      return api("/api/devices", { method: "POST" });
    },
    conf: function () {
      return api("/api/devices/conf");
    },
    reissue: function () {
      return api("/api/devices/reissue", { method: "POST" });
    },
    revoke: function () {
      return api("/api/devices/revoke", { method: "POST" });
    },
    adminPending: function () {
      return api("/api/admin/pending");
    },
    adminApprove: function (telegramId) {
      return api("/api/admin/approve", {
        method: "POST",
        body: JSON.stringify({ telegram_id: telegramId }),
      });
    },
    adminDeny: function (telegramId) {
      return api("/api/admin/deny", {
        method: "POST",
        body: JSON.stringify({ telegram_id: telegramId }),
      });
    },
    adminRevoke: function (telegramId) {
      return api("/api/admin/revoke", {
        method: "POST",
        body: JSON.stringify({ telegram_id: telegramId }),
      });
    },
    adminTraffic: function () {
      return api("/api/admin/traffic");
    },
  };
})(typeof window !== "undefined" ? window : this);
