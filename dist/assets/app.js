/* 겜픽 레이더 - 카운트다운 + 목록 필터 (외부 라이브러리 없음) */
(function () {
  "use strict";

  var KST_OFFSET_MS = 9 * 60 * 60 * 1000;

  function pad(n) {
    return n < 10 ? "0" + n : String(n);
  }

  function renderCountdown(el) {
    var end = Date.parse(el.getAttribute("data-end"));
    if (isNaN(end)) return;
    var diff = end - Date.now();
    if (diff <= 0) {
      el.textContent = "종료됨";
      el.classList.add("is-expired");
      el.classList.remove("is-soon");
      return;
    }
    var total = Math.floor(diff / 1000);
    var days = Math.floor(total / 86400);
    var hours = Math.floor((total % 86400) / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var seconds = total % 60;
    var text;
    if (days > 0) {
      text = days + "일 " + pad(hours) + ":" + pad(minutes) + ":" + pad(seconds) + " 남음";
    } else {
      text = pad(hours) + ":" + pad(minutes) + ":" + pad(seconds) + " 남음";
    }
    el.textContent = (el.getAttribute("data-prefix") || "") + text;
    el.classList.toggle("is-soon", diff < 24 * 60 * 60 * 1000);
    el.classList.remove("is-expired");
    el.setAttribute(
      "aria-label",
      "종료까지 " + text.replace(" 남음", "") + " (한국시간 " + el.getAttribute("data-end-label") + " 마감)"
    );
  }

  function tick() {
    document.querySelectorAll("[data-countdown]").forEach(renderCountdown);
  }

  var timer = window.setInterval(tick, 1000);
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      window.clearInterval(timer);
    } else {
      timer = window.setInterval(tick, 1000);
      tick();
    }
  });

  // ------------------------------------------------------------- filter
  var input = document.getElementById("search-input");
  var cards = Array.prototype.slice.call(document.querySelectorAll("[data-card]"));
  var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var resultNote = document.getElementById("result-note");
  var emptyBox = document.getElementById("search-empty");
  var sections = Array.prototype.slice.call(document.querySelectorAll("[data-section]"));
  var state = { query: "", filter: "all" };

  function normalize(text) {
    return (text || "").toLowerCase().replace(/\s+/g, " ").trim();
  }

  function matches(card) {
    if (state.filter !== "all") {
      var store = card.getAttribute("data-store");
      var status = card.getAttribute("data-status");
      if (state.filter === "epic" || state.filter === "steam") {
        if (store !== state.filter) return false;
      } else if (status !== state.filter) {
        return false;
      }
    }
    if (!state.query) return true;
    var hay = normalize(card.getAttribute("data-search"));
    return state.query.split(" ").every(function (token) {
      return hay.indexOf(token) !== -1;
    });
  }

  function apply() {
    var visible = 0;
    cards.forEach(function (card) {
      var ok = matches(card);
      card.hidden = !ok;
      if (ok) visible += 1;
    });
    sections.forEach(function (section) {
      var own = section.querySelectorAll("[data-card]");
      if (!own.length) return;
      var shown = section.querySelectorAll("[data-card]:not([hidden])").length;
      section.hidden = shown === 0;
    });
    if (resultNote) {
      if (!state.query && state.filter === "all") {
        resultNote.textContent = "전체 " + visible + "건을 보여 주고 있습니다.";
      } else {
        resultNote.textContent = "조건에 맞는 항목 " + visible + "건";
      }
    }
    if (emptyBox) emptyBox.hidden = visible !== 0;
    var searching = Boolean(state.query) || state.filter !== "all";
    document.querySelectorAll("[data-hide-on-search]").forEach(function (el) {
      el.hidden = searching;
    });
    chips.forEach(function (chip) {
      chip.setAttribute("aria-pressed", chip.getAttribute("data-filter") === state.filter ? "true" : "false");
    });
    var params = new URLSearchParams();
    if (state.query) params.set("q", state.query);
    if (state.filter !== "all") params.set("filter", state.filter);
    var qs = params.toString();
    var url = window.location.pathname + (qs ? "?" + qs : "") + window.location.hash;
    window.history.replaceState(null, "", url);
  }

  if (input && cards.length) {
    var params = new URLSearchParams(window.location.search);
    state.query = normalize(params.get("q") || "");
    var initialFilter = params.get("filter") || "all";
    if (initialFilter && chips.some(function (c) { return c.getAttribute("data-filter") === initialFilter; })) {
      state.filter = initialFilter;
    }
    input.value = params.get("q") || "";

    input.addEventListener("input", function () {
      state.query = normalize(input.value);
      apply();
    });

    var clear = document.getElementById("search-clear");
    if (clear) {
      clear.addEventListener("click", function () {
        input.value = "";
        state.query = "";
        input.focus();
        apply();
      });
    }

    chips.forEach(function (chip) {
      chip.addEventListener("click", function () {
        state.filter = chip.getAttribute("data-filter") || "all";
        apply();
      });
    });

    var form = input.closest("form");
    if (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        apply();
      });
    }

    apply();
  }

  tick();
})();
