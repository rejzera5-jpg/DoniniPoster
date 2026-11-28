// Donini: вкладка Instagram для сторис открыта «как телефон» — подменяем признаки браузера (только в этой вкладке).
(() => {
  try {
    if (location.hash.includes("donini-mobile")) sessionStorage.setItem("donini-mobile", "1");
    if (sessionStorage.getItem("donini-mobile") !== "1") return;
    const ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";
    const def = (o, k, v) => { try { Object.defineProperty(o, k, { get: () => v, configurable: true }); } catch (e) {} };
    def(Navigator.prototype, "userAgent", ua);
    def(Navigator.prototype, "appVersion", ua.slice(8));
    def(Navigator.prototype, "platform", "iPhone");
    def(Navigator.prototype, "vendor", "Apple Computer, Inc.");
    def(Navigator.prototype, "maxTouchPoints", 5);
    def(Navigator.prototype, "userAgentData", undefined);
  } catch (e) {}
})();
