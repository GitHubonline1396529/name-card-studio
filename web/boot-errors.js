/* Boot error banner: show script failures and the browser UA at the page top. */

(function () {
  var BANNER_ID = "boot-error";
  var TEXT_ID = "boot-error-text";

  function ensureBanner() {
    var banner = document.getElementById(BANNER_ID);
    if (banner) {
      return banner;
    }
    banner = document.createElement("div");
    banner.id = BANNER_ID;
    banner.setAttribute("role", "alert");
    banner.style.cssText = [
      "position:fixed",
      "left:0",
      "right:0",
      "top:0",
      "z-index:2147483647",
      "max-height:45vh",
      "overflow:auto",
      "padding:10px 12px",
      "background:#7f1d1d",
      "color:#fff",
      "font:13px/1.5 system-ui,sans-serif",
      "white-space:pre-wrap",
      "word-break:break-word",
      "box-shadow:0 2px 8px rgba(0,0,0,.35)",
    ].join(";");

    var text = document.createElement("span");
    text.id = TEXT_ID;
    banner.appendChild(text);

    var close = document.createElement("button");
    close.type = "button";
    close.textContent = "×";
    close.setAttribute("aria-label", "关闭错误提示");
    close.style.cssText = [
      "float:right",
      "margin-left:12px",
      "padding:0 2px",
      "border:0",
      "background:transparent",
      "color:#fff",
      "font-size:18px",
      "line-height:1",
      "cursor:pointer",
    ].join(";");
    close.addEventListener("click", function () {
      banner.remove();
    });
    banner.appendChild(close);

    (document.body || document.documentElement).appendChild(banner);
    return banner;
  }

  function report(title, detail) {
    var lines = [title];
    if (detail) {
      lines.push(detail);
    }
    if (navigator.userAgent) {
      lines.push(navigator.userAgent);
    }
    var message = lines.join("\n");
    var banner = ensureBanner();
    var text = banner.querySelector("#" + TEXT_ID);
    if (text) {
      text.textContent = message;
    }
    window.__bootError = message;
  }

  window.__showBootError = report;

  window.addEventListener(
    "error",
    function (event) {
      var target = event.target;
      if (target && target !== window && target.tagName) {
        var tag = target.tagName;
        if (tag === "SCRIPT" || tag === "LINK") {
          report(
            "前端资源加载失败：" + (target.src || target.href || ""),
            "请强制刷新页面；如果再次出现，请在手机浏览器直接打开该地址。"
          );
        }
        return;
      }
      if (!event.message) {
        return;
      }
      var where = event.filename
        ? event.filename + ":" + event.lineno + ":" + event.colno
        : "";
      report("页面脚本出错：" + event.message, where);
    },
    true
  );

  window.addEventListener("unhandledrejection", function (event) {
    var reason = event.reason;
    var detail =
      reason && (reason.stack || reason.message)
        ? reason.stack || reason.message
        : String(reason);
    report("页面脚本未处理异常", detail);
  });

  // Old engines may ignore type="module" without firing an error event.
  setTimeout(function () {
    if (window.__appBooted || window.__bootError) {
      return;
    }
    report(
      "页面脚本没有执行",
      "浏览器可能不支持 ES module、脚本被拦截或网络未加载完成。请强制刷新后重试；仍然不行时换用系统浏览器或 Chrome。"
    );
  }, 10000);
})();
