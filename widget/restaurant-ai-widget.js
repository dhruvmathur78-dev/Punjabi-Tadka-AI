/*
 * Restaurant AI website widget (Update 4)
 *
 * Add to any restaurant/cafe website before </body>:
 *
 * <script
 *   src="https://YOUR-API-DOMAIN/widget.js"
 *   data-restaurant-id="punjabi-tadka"
 *   data-api-url="https://YOUR-API-DOMAIN"
 *   data-color="#1B5E20">
 * </script>
 *
 * The widget talks only to the public Restaurant AI API. No API key is ever
 * placed in this file or in the restaurant website.
 */
(function () {
  "use strict";

  var script = document.currentScript;
  var restaurantId = ((script && script.dataset.restaurantId) || "punjabi-tadka").trim();
  var apiUrl = ((script && script.dataset.apiUrl) || "").trim().replace(/\/+$/, "");
  var color = (script && script.dataset.color) || "#1B5E20";
  if (!/^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(color) || /^#(?:fff|ffffff)$/i.test(color)) color = "#1B5E20";
  if (window.__restaurantAiWidgetLoaded) return;
  if (!document.body) {
    document.addEventListener("DOMContentLoaded", function () {
      var clone = document.createElement("script");
      clone.src = script && script.src;
      clone.dataset.restaurantId = restaurantId;
      clone.dataset.apiUrl = apiUrl;
      clone.dataset.color = color;
      document.body.appendChild(clone);
    });
    return;
  }
  window.__restaurantAiWidgetLoaded = true;
  if (!apiUrl && script && script.src) {
    try { apiUrl = new URL(script.src).origin; } catch (e) { apiUrl = ""; }
  }

  var state = {
    restaurant: null,
    history: [],
    cart: {}, // key -> {name, category, variant, price, quantity}
    orderKey: "", bookingKey: "",
    loaded: false
  };

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#039;");
  }
  function money(amount) {
    return "₹" + Number(amount || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
  }
  function formatAnswer(text) {
    return esc(text)
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
  }
  function newIdempotencyKey() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return Date.now() + "-" + Math.random().toString(16).slice(2);
  }
  function api(path, options) {
    options = options || {};
    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller ? setTimeout(function () { controller.abort(); }, 30000) : null;
    if (controller) options.signal = controller.signal;
    return fetch(apiUrl + path, options).then(function (response) {
      if (timer) clearTimeout(timer);
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) {
          var detail = data.detail;
          if (Array.isArray(detail)) detail = detail.map(function (d) { return ((d.loc || []).slice(-1)[0] || "Input") + ": " + (d.msg || "Invalid input"); }).join("; ");
          throw new Error(detail || "Something went wrong. Please try again.");
        }
        return data;
      });
    }).catch(function (error) {
      if (timer) clearTimeout(timer);
      if (error && error.name === "AbortError") throw new Error("Request timed out. Please try again.");
      throw error;
    });
  }
  function cartItems() {
    return Object.keys(state.cart).map(function (key) {
      var item = state.cart[key];
      return {
        key: key, name: item.name, category: item.category || "", variant: item.variant,
        price: item.price, quantity: item.quantity,
        lineTotal: item.price * item.quantity
      };
    });
  }
  function cartTotal() {
    return cartItems().reduce(function (sum, item) { return sum + item.lineTotal; }, 0);
  }
  function cartCount() {
    return cartItems().reduce(function (sum, item) { return sum + item.quantity; }, 0);
  }

  var style = document.createElement("style");
  style.textContent = [
    "#rai-button{position:fixed;right:18px;bottom:18px;z-index:999999;border:0;border-radius:999px;",
    "background:" + color + ";color:#fff;padding:14px 20px;font:600 15px system-ui,sans-serif;",
    "box-shadow:0 8px 28px rgba(0,0,0,.28);cursor:pointer}",
    "#rai-panel{position:fixed;right:18px;bottom:82px;z-index:999999;width:min(390px,calc(100vw - 24px));",
    "height:min(640px,calc(100dvh - 110px));background:#fff;color:#17211a;border-radius:20px;",
    "box-shadow:0 18px 55px rgba(0,0,0,.32);display:none;flex-direction:column;overflow:hidden;",
    "font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;color-scheme:light}",
    "#rai-panel.rai-open{display:flex}",
    ".rai-head{background:" + color + ";color:#fff;padding:14px 16px;display:flex;align-items:flex-start;justify-content:space-between;gap:12px}",
    ".rai-head-text{min-width:0}",
    ".rai-close{flex:0 0 auto;border:0;background:rgba(255,255,255,.18);color:#fff;width:36px;height:36px;border-radius:999px;font-size:24px;line-height:1;cursor:pointer}",
    ".rai-head h3{margin:0;font-size:18px}.rai-head p{margin:2px 0 0;opacity:.88;font-size:12px}",
    ".rai-tabs{display:flex;border-bottom:1px solid #e3e8e4;background:#f7faf7}",
    ".rai-tab{flex:1;border:0;background:transparent;padding:11px 4px;cursor:pointer;font-weight:600;color:#405047}",
    ".rai-tab.rai-active{color:" + color + ";box-shadow:inset 0 -3px " + color + "}",
    ".rai-body{flex:1;overflow-y:auto;overflow-x:hidden;padding:14px;background:#fbfdfb!important;color:#17211a!important;box-sizing:border-box}",
    "#rai-panel .rai-msg,#rai-panel .rai-bot,#rai-panel .rai-suggestions{color:#17211a!important}",
    "#rai-panel .rai-bot{background:#eef5ef!important}",
    "#rai-panel .rai-chip{background:#fff!important;color:#17211a!important}",
    "#rai-panel input,#rai-panel select,#rai-panel textarea{background:#fff!important;color:#17211a!important;color-scheme:light}",
    "#rai-panel input::placeholder,#rai-panel textarea::placeholder{color:#68766d!important;opacity:1}",
    "#rai-panel button,#rai-panel input,#rai-panel select,#rai-panel textarea{font:inherit}",
    "#rai-panel .rai-chip,#rai-panel .rai-card,#rai-panel .rai-card h4,#rai-panel .rai-card p,",
    "#rai-panel .rai-card strong,#rai-panel label{color:#17211a}",
    ".rai-view{display:none}.rai-view.rai-active{display:block}",
    ".rai-msg{max-width:88%;padding:10px 12px;border-radius:15px;margin:8px 0;white-space:normal}",
    ".rai-bot{background:#eef5ef;color:#17211a;border-bottom-left-radius:4px}",
    ".rai-user{background:" + color + ";color:#fff;margin-left:auto;border-bottom-right-radius:4px}",
    ".rai-suggestions{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0}",
    ".rai-chip{border:1px solid #cfe0d1;background:#fff;color:#17211a;border-radius:999px;padding:7px 10px;cursor:pointer}",
    ".rai-inputrow{display:flex;gap:8px;padding:12px;border-top:1px solid #e3e8e4;background:#fff}",
    ".rai-inputrow input{flex:1;border:1px solid #ccd8ce;border-radius:999px;padding:11px 14px;min-width:0;background:#fff;color:#17211a}",
    ".rai-send,.rai-primary{border:0;border-radius:999px;background:" + color + ";color:#fff;",
    "padding:11px 16px;font-weight:700;cursor:pointer}",
    ".rai-card{border:1px solid #e0e9e1;border-radius:15px;padding:12px;margin:10px 0;background:#fff;color:#17211a}",
    ".rai-card h4{margin:0 0 4px;font-size:15px;color:#17211a}.rai-card p{color:#17211a}",
    ".rai-card strong{color:" + color + "}.rai-muted{color:#68766d;font-size:12px}",
    ".rai-row{display:flex;gap:8px;align-items:center;justify-content:space-between}",
    ".rai-card select,.rai-card input,.rai-form input,.rai-form select,.rai-form textarea{",
    "width:100%;box-sizing:border-box;border:1px solid #ccd8ce;border-radius:10px;padding:10px;margin:5px 0 10px;background:#fff;color:#17211a}",
    ".rai-form label{display:block;min-width:0;font-weight:600;font-size:13px;color:#17211a}",
    "#rai-panel input[type=date],#rai-panel input[type=time]{box-sizing:border-box;min-width:0;max-width:100%;width:100%}",
    ".rai-status{padding:10px 12px;border-radius:12px;background:#eef5ef;color:#17211a;margin:10px 0}",
    ".rai-error{background:#fff0f0;color:#8b1e1e}",
    ".rai-search{width:100%;box-sizing:border-box;border:1px solid #ccd8ce;border-radius:999px;padding:11px 14px;background:#fff;color:#17211a}",
    "@media(max-width:520px){#rai-panel{right:12px;bottom:76px}#rai-button{right:12px;bottom:12px}}"
  ].join("");
  document.head.appendChild(style);

  var button = document.createElement("button");
  button.id = "rai-button";
  button.type = "button";
  button.textContent = "🍽️ Chat / Order";
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "rai-panel");
  document.body.appendChild(button);

  var panel = document.createElement("section");
  panel.id = "rai-panel";
  panel.setAttribute("aria-label", "Restaurant AI chat and ordering");
  panel.setAttribute("role", "dialog");
  panel.innerHTML =
    '<div class="rai-head"><div class="rai-head-text"><h3 id="rai-title">Restaurant AI</h3>' +
    '<p id="rai-subtitle">Chat, menu, order request and table booking</p></div>' +
    '<button type="button" class="rai-close" id="rai-close" aria-label="Close Restaurant AI">×</button></div>' +
    '<nav class="rai-tabs">' +
    '<button type="button" class="rai-tab rai-active" data-view="chat" aria-selected="true">Chat</button>' +
    '<button type="button" class="rai-tab" data-view="menu" aria-selected="false">Menu</button>' +
    '<button type="button" class="rai-tab" data-view="cart" aria-selected="false">Cart <span id="rai-cart-count"></span></button>' +
    '<button type="button" class="rai-tab" data-view="book" aria-selected="false">Book Table</button></nav>' +
    '<div class="rai-body" id="rai-body">' +
    '<div class="rai-view rai-active" id="rai-view-chat">' +
    '<div id="rai-messages" aria-live="polite"></div><div class="rai-suggestions" id="rai-suggestions"></div></div>' +
    '<div class="rai-view" id="rai-view-menu">' +
    '<label class="rai-muted" for="rai-menu-search">Search menu</label><input class="rai-search" id="rai-menu-search" type="search" placeholder="Search dish, e.g. kulcha">' +
    '<div id="rai-menu-list"></div></div>' +
    '<div class="rai-view" id="rai-view-cart"><div id="rai-cart-list"></div>' +
    '<form class="rai-form" id="rai-order-form">' +
    '<label>Your name<input name="name" required maxlength="100" autocomplete="name"></label>' +
    '<label>Phone / WhatsApp<input name="phone" required type="tel" inputmode="tel" maxlength="30" autocomplete="tel"></label>' +
    '<label>Order type<select name="order_type" id="rai-order-type"><option>Pickup</option>' +
    '<option>Home delivery</option><option>Dine-in</option></select></label>' +
    '<label id="rai-address-label" style="display:none">Delivery address<textarea name="address" id="rai-address" rows="2" maxlength="500"></textarea></label>' +
    '<label>Note<textarea name="note" rows="2" maxlength="500"></textarea></label>' +
    '<button class="rai-primary" type="submit" style="width:100%">Place order request</button></form>' +
    '<div id="rai-order-status" aria-live="polite"></div></div>' +
    '<div class="rai-view" id="rai-view-book">' +
    '<form class="rai-form" id="rai-booking-form">' +
    '<label>Your name<input name="name" required maxlength="100" autocomplete="name"></label>' +
    '<label>Phone / WhatsApp<input name="phone" required type="tel" inputmode="tel" maxlength="30" autocomplete="tel"></label>' +
    '<label>Date<input name="date" type="date" required></label>' +
    '<label>Time<input name="time" type="time" required value="19:00"></label>' +
    '<label>Guests<input name="guests" type="number" min="1" max="100" value="2" required></label>' +
    '<label>Note<textarea name="note" rows="2" maxlength="500"></textarea></label>' +
    '<button class="rai-primary" type="submit" style="width:100%">Request table booking</button>' +
    '<div id="rai-booking-status" aria-live="polite"></div></form></div>' +
    '</div>' +
    '<form class="rai-inputrow" id="rai-chat-form">' +
    '<input id="rai-question" aria-label="Ask Restaurant AI" maxlength="1000" placeholder="Ask about menu, timing, parking..." autocomplete="off" style="background:#fff!important;color:#17211a!important">' +
    '<button class="rai-send" type="submit">Send</button></form>';
  document.body.appendChild(panel);

  function el(id) { return document.getElementById(id); }
  function showView(name) {
    panel.querySelectorAll(".rai-tab").forEach(function (tab) {
      tab.classList.toggle("rai-active", tab.dataset.view === name);
      tab.setAttribute("aria-selected", tab.dataset.view === name ? "true" : "false");
    });
    panel.querySelectorAll(".rai-view").forEach(function (view) {
      view.classList.toggle("rai-active", view.id === "rai-view-" + name);
    });
    el("rai-chat-form").style.display = name === "chat" ? "flex" : "none";
    if (name === "cart") renderCart();
    el("rai-body").scrollTop = 0;
  }
  panel.querySelectorAll(".rai-tab").forEach(function (tab) {
    tab.addEventListener("click", function () { showView(tab.dataset.view); });
  });

  function addMessage(role, text) {
    var div = document.createElement("div");
    div.className = "rai-msg " + (role === "user" ? "rai-user" : "rai-bot");
    if (role !== "user") {
      div.style.setProperty("background", "#eef5ef", "important");
      div.style.setProperty("color", "#17211a", "important");
    } else {
      div.style.setProperty("background", "#1b5e20", "important");
      div.style.setProperty("color", "#ffffff", "important");
    }
    div.innerHTML = formatAnswer(text);
    el("rai-messages").appendChild(div);
    div.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  function ask(question) {
    if (!question.trim() || state.asking) return;
    state.asking = true;
    addMessage("user", question);
    var priorHistory = state.history.slice(-6);
    state.history.push({ role: "user", content: question });
    state.history = state.history.slice(-20);
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question, history: priorHistory })
    }).then(function (data) {
      addMessage("assistant", data.answer);
      if (!data || typeof data.answer !== "string") throw new Error("Invalid response. Please try again.");
      state.history.push({ role: "assistant", content: data.answer.slice(0, 1000) });
      state.history = state.history.slice(-20);
    }).catch(function (error) {
      addMessage("assistant", error.message);
    }).then(function () { state.asking = false; });
  }

  function renderMenu(filter) {
    if (!state.restaurant) return;
    var text = (filter || "").trim().toLowerCase();
    var allItems = state.restaurant.menu.filter(function (item) {
      var haystack = (item.name + " " + item.category + " " + (item.description || "") + " " + (item.veg ? "veg vegetarian" : "non-veg") + " " + (item.spice_level || "")).toLowerCase();
      return !text || text.split(/\s+/).every(function (word) { return haystack.indexOf(word) !== -1; });
    });
    var items = allItems.sort(function (a, b) {
      return Number(Boolean(b.popular)) - Number(Boolean(a.popular));
    }).slice(0, 40);
    var menuCountNote = allItems.length > items.length ? '<p class="rai-status">Showing ' + items.length + " of " + allItems.length + " dishes. Search to narrow the list.</p>" : "";
    el("rai-menu-list").innerHTML = menuCountNote + (items.length ? items.map(function (item, index) {
      var variants = item.variants || [];
      var price = variants.length
        ? variants.map(function (v) { return v.name + " " + money(v.price); }).join(" / ")
        : "MRP / price not added";
      var controls = variants.length
        ? '<div class="rai-row"><select aria-label="Choose size for ' + esc(item.name) + '" id="rai-variant-' + index + '">' +
          variants.map(function (v) {
            return '<option value="' + esc(v.name) + '">' + esc(v.name) + " — " + money(v.price) + "</option>";
          }).join("") + '</select>' +
          '<button class="rai-primary rai-add" data-index="' + index + '">Add</button></div>'
        : '<p class="rai-muted">Online cart is not available for MRP items.</p>';
      return '<article class="rai-card"><h4>' + esc(item.name) + (item.popular ? " ⭐" : "") + "</h4>" +
        '<div class="rai-muted">' + esc(item.category) + " • " + (item.veg ? "Veg" : "Non-veg") +
        " • " + esc(item.spice_level || "Medium") + "</div>" +
        (item.description ? "<p>" + esc(item.description) + "</p>" : "") +
        "<p><strong>" + esc(price) + "</strong></p>" + controls + "</article>";
    }).join("") : '<p class="rai-status">No dishes match your search.</p>');

    el("rai-menu-list").querySelectorAll(".rai-add").forEach(function (addButton) {
      addButton.addEventListener("click", function () {
        var index = Number(addButton.dataset.index);
        var item = items[index];
        var variantName = el("rai-variant-" + index).value;
        var variant = item.variants.filter(function (v) { return v.name === variantName; })[0];
        var key = String(item.category || "").toLowerCase() + "|" + item.name.toLowerCase() + "|" + variantName.toLowerCase();
        if (!state.cart[key]) {
          state.cart[key] = { name: item.name, category: item.category || "", variant: variantName, price: variant.price, quantity: 0 };
        }
        state.cart[key].quantity = Math.min(50, state.cart[key].quantity + 1);
        state.orderKey = "";
        updateCartCount();
        addButton.textContent = "Added ✓";
        setTimeout(function () { addButton.textContent = "Add"; }, 1200);
      });
    });
  }

  function updateOrderFormVisibility() {
    var hasItems = cartItems().length > 0;
    el("rai-order-form").style.display = hasItems ? "" : "none";
    var isDelivery = el("rai-order-type").value === "Home delivery";
    el("rai-address-label").style.display = isDelivery ? "" : "none";
    el("rai-address").required = isDelivery;
    if (!isDelivery) el("rai-address").value = "";
  }
  function updateCartCount() {
    var count = cartCount();
    el("rai-cart-count").textContent = count ? "(" + count + ")" : "";
  }
  function renderCart() {
    var items = cartItems();
    updateCartCount();
    if (!items.length) {
      el("rai-cart-list").innerHTML =
        '<p class="rai-status">Your cart is empty. Add dishes from the Menu tab.</p>';
      updateOrderFormVisibility();
      return;
    }
    el("rai-cart-list").innerHTML = items.map(function (item) {
      return '<div class="rai-card"><div class="rai-row"><strong>' + esc(item.name) +
        "</strong><strong>" + money(item.lineTotal) + "</strong></div>" +
        '<div class="rai-muted">' + (item.category ? esc(item.category) + " • " : "") + esc(item.variant) + " • " + money(item.price) + " each</div>" +
        '<div class="rai-row"><span>Quantity: ' + item.quantity + "</span>" +
        '<span><button type="button" class="rai-chip rai-minus" aria-label="Decrease quantity" data-key="' + esc(item.key) + '">−</button> ' +
        '<button type="button" class="rai-chip rai-plus" aria-label="Increase quantity" data-key="' + esc(item.key) + '">+</button> ' +
        '<button type="button" class="rai-chip rai-remove" data-key="' + esc(item.key) + '">Remove</button></span></div></div>';
    }).join("") + '<h3>Total: ' + money(cartTotal()) + "</h3>" +
      '<p class="rai-muted">Taxes/delivery and final confirmation are as confirmed by the restaurant. No online payment is taken here.</p>';
    updateOrderFormVisibility();
    el("rai-cart-list").querySelectorAll(".rai-plus").forEach(function (btn) {
      btn.addEventListener("click", function () { state.cart[btn.dataset.key].quantity = Math.min(50, state.cart[btn.dataset.key].quantity + 1); renderCart(); });
    });
    el("rai-cart-list").querySelectorAll(".rai-minus").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.cart[btn.dataset.key].quantity -= 1;
        if (state.cart[btn.dataset.key].quantity <= 0) delete state.cart[btn.dataset.key];
        renderCart();
      });
    });
    el("rai-cart-list").querySelectorAll(".rai-remove").forEach(function (btn) {
      btn.addEventListener("click", function () { delete state.cart[btn.dataset.key]; renderCart(); });
    });
  }

  function loadRestaurant() {
    if (state.loaded) return;
    state.loaded = true;
    api("/api/restaurants/" + encodeURIComponent(restaurantId))
      .then(function (data) {
        state.restaurant = data;
        var profile = data.profile || {};
        el("rai-title").textContent = profile.name || "Restaurant AI";
        el("rai-subtitle").textContent =
          (profile.opening_time || "") + " - " + (profile.closing_time || "") +
          (profile.address ? " • " + profile.address : "");
        addMessage("assistant",
          "Namaste! I am the AI assistant for **" + (profile.name || "this restaurant") +
          "**. Ask me about the menu, popular dishes, timings, parking, or use Menu / Cart / Book Table.");
        ["Show me the menu", "Sabse accha dish kya hai?", "Family dinner ke liye recommend karo",
         "Veg dishes under ₹200", "Restaurant kab band hota hai?"].forEach(function (text) {
          var chip = document.createElement("button");
          chip.type = "button"; chip.className = "rai-chip"; chip.textContent = text;
          chip.style.setProperty("background", "#ffffff", "important");
          chip.style.setProperty("color", "#17211a", "important");
          chip.addEventListener("click", function () { ask(text); });
          el("rai-suggestions").appendChild(chip);
        });
        renderMenu("");
        renderCart();
      })
      .catch(function (error) {
        state.loaded = false; // allow retry on next open
        addMessage("assistant", error.message);
      });
  }

  function closePanel() {
    panel.classList.remove("rai-open");
    button.setAttribute("aria-expanded", "false");
    button.focus();
  }
  el("rai-close").addEventListener("click", closePanel);
  el("rai-order-type").addEventListener("change", updateOrderFormVisibility);
  updateOrderFormVisibility();
  button.addEventListener("click", function () {
    panel.classList.toggle("rai-open");
    var open = panel.classList.contains("rai-open");
    button.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) { loadRestaurant(); el("rai-question").focus(); }
  });
  panel.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closePanel();
  });
  el("rai-chat-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var input = el("rai-question");
    ask(input.value);
    input.value = "";
  });
  el("rai-menu-search").addEventListener("input", function (event) {
    renderMenu(event.target.value);
  });
  el("rai-order-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = new FormData(event.target);
    var status = el("rai-order-status");
    if (!cartItems().length) {
      status.innerHTML = '<p class="rai-status rai-error">Your cart is empty.</p>';
      return;
    }
    var submitBtn = event.target.querySelector('[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        customer: {
          name: form.get("name"), phone: form.get("phone"),
          order_type: form.get("order_type"), address: form.get("address"),
          note: form.get("note"), idempotency_key: state.orderKey || (state.orderKey = newIdempotencyKey())
        },
        items: cartItems().map(function (item) {
          return { name: item.name, category: item.category || "", variant: item.variant, quantity: item.quantity };
        })
      })
    }).then(function (data) {
      state.cart = {}; state.orderKey = "";
      renderCart();
      status.innerHTML = '<p class="rai-status">Order request placed. Order ID: <strong>' +
        esc(data.order_id) + "</strong>. Total: <strong>" + money(data.total) +
        "</strong>. The restaurant will confirm it.</p>";
    }).catch(function (error) {
      status.innerHTML = '<p class="rai-status rai-error">' + esc(error.message) + "</p>";
    }).then(function () { if (submitBtn) submitBtn.disabled = false; });
  });
  el("rai-booking-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = new FormData(event.target);
    var status = el("rai-booking-status");
    var submitBtn = event.target.querySelector('[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        customer: { name: form.get("name"), phone: form.get("phone"), idempotency_key: state.bookingKey || (state.bookingKey = newIdempotencyKey()) },
        date: form.get("date"), time: form.get("time"),
        guests: Number(form.get("guests")), note: form.get("note")
      })
    }).then(function (data) {
      state.bookingKey = "";
      event.target.reset();
      status.innerHTML = '<p class="rai-status">Table booking request sent. Booking ID: <strong>' +
        esc(data.booking_id) + "</strong> for " + esc(data.date) + " at " + esc(data.time) +
        ". The restaurant will confirm it.</p>";
    }).catch(function (error) {
      status.innerHTML = '<p class="rai-status rai-error">' + esc(error.message) + "</p>";
    }).then(function () { if (submitBtn) submitBtn.disabled = false; });
  });
  var dateInput = panel.querySelector('input[name="date"]');
  if (dateInput) {
    var now = new Date();
dateInput.min = now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0") + "-" + String(now.getDate()).padStart(2, "0");
    var maxDate = new Date(now.getTime() + 90 * 86400000);
    dateInput.max = maxDate.getFullYear() + "-" + String(maxDate.getMonth() + 1).padStart(2, "0") + "-" + String(maxDate.getDate()).padStart(2, "0");
  }
})();
