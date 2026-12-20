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
  var restaurantId = (script && script.dataset.restaurantId) || "punjabi-tadka";
  var apiUrl = ((script && script.dataset.apiUrl) || "").replace(/\/$/, "");
  var color = (script && script.dataset.color) || "#1B5E20";
  if (!apiUrl && script && script.src) {
    try { apiUrl = new URL(script.src).origin; } catch (e) { apiUrl = ""; }
  }

  var state = {
    restaurant: null,
    history: [],
    cart: {}, // key -> {name, variant, price, quantity}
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
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br>");
  }
  function api(path, options) {
    return fetch(apiUrl + path, options).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) {
          throw new Error(data.detail || "Something went wrong. Please try again.");
        }
        return data;
      });
    });
  }
  function cartItems() {
    return Object.keys(state.cart).map(function (key) {
      var item = state.cart[key];
      return {
        key: key, name: item.name, variant: item.variant,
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
    "height:min(640px,calc(100vh - 110px));background:#fff;color:#17211a;border-radius:20px;",
    "box-shadow:0 18px 55px rgba(0,0,0,.32);display:none;flex-direction:column;overflow:hidden;",
    "font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;color-scheme:light}",
    "#rai-panel.rai-open{display:flex}",
    ".rai-head{background:" + color + ";color:#fff;padding:14px 16px}",
    ".rai-head h3{margin:0;font-size:18px}.rai-head p{margin:2px 0 0;opacity:.88;font-size:12px}",
    ".rai-tabs{display:flex;border-bottom:1px solid #e3e8e4;background:#f7faf7}",
    ".rai-tab{flex:1;border:0;background:transparent;padding:11px 4px;cursor:pointer;font-weight:600;color:#405047}",
    ".rai-tab.rai-active{color:" + color + ";box-shadow:inset 0 -3px " + color + "}",
    ".rai-body{flex:1;overflow:auto;padding:14px;background:#fbfdfb!important;color:#17211a!important}",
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
    ".rai-form label{font-weight:600;font-size:13px;color:#17211a}",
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
  document.body.appendChild(button);

  var panel = document.createElement("section");
  panel.id = "rai-panel";
  panel.setAttribute("aria-label", "Restaurant AI chat and ordering");
  panel.innerHTML =
    '<div class="rai-head"><h3 id="rai-title">Restaurant AI</h3>' +
    '<p id="rai-subtitle">Chat, menu, order request and table booking</p></div>' +
    '<nav class="rai-tabs">' +
    '<button class="rai-tab rai-active" data-view="chat">Chat</button>' +
    '<button class="rai-tab" data-view="menu">Menu</button>' +
    '<button class="rai-tab" data-view="cart">Cart <span id="rai-cart-count"></span></button>' +
    '<button class="rai-tab" data-view="book">Book Table</button></nav>' +
    '<div class="rai-body">' +
    '<div class="rai-view rai-active" id="rai-view-chat">' +
    '<div id="rai-messages"></div><div class="rai-suggestions" id="rai-suggestions"></div></div>' +
    '<div class="rai-view" id="rai-view-menu">' +
    '<input class="rai-search" id="rai-menu-search" placeholder="Search dish, e.g. kulcha">' +
    '<div id="rai-menu-list"></div></div>' +
    '<div class="rai-view" id="rai-view-cart"><div id="rai-cart-list"></div>' +
    '<form class="rai-form" id="rai-order-form">' +
    '<label>Your name<input name="name" required autocomplete="name"></label>' +
    '<label>Phone / WhatsApp<input name="phone" required autocomplete="tel"></label>' +
    '<label>Order type<select name="order_type"><option>Pickup</option>' +
    '<option>Home delivery</option><option>Dine-in</option></select></label>' +
    '<label>Delivery address<textarea name="address" rows="2"></textarea></label>' +
    '<label>Note<textarea name="note" rows="2"></textarea></label>' +
    '<button class="rai-primary" type="submit" style="width:100%">Place order request</button>' +
    '<div id="rai-order-status"></div></form></div>' +
    '<div class="rai-view" id="rai-view-book">' +
    '<form class="rai-form" id="rai-booking-form">' +
    '<label>Your name<input name="name" required autocomplete="name"></label>' +
    '<label>Phone / WhatsApp<input name="phone" required autocomplete="tel"></label>' +
    '<label>Date<input name="date" type="date" required></label>' +
    '<label>Time<input name="time" type="time" required value="19:00"></label>' +
    '<label>Guests<input name="guests" type="number" min="1" max="100" value="2" required></label>' +
    '<label>Note<textarea name="note" rows="2"></textarea></label>' +
    '<button class="rai-primary" type="submit" style="width:100%">Request table booking</button>' +
    '<div id="rai-booking-status"></div></form></div>' +
    '</div>' +
    '<form class="rai-inputrow" id="rai-chat-form">' +
    '<input id="rai-question" placeholder="Ask about menu, timing, parking..." autocomplete="off" style="background:#fff!important;color:#17211a!important">' +
    '<button class="rai-send" type="submit">Send</button></form>';
  document.body.appendChild(panel);

  function el(id) { return document.getElementById(id); }
  function showView(name) {
    panel.querySelectorAll(".rai-tab").forEach(function (tab) {
      tab.classList.toggle("rai-active", tab.dataset.view === name);
    });
    panel.querySelectorAll(".rai-view").forEach(function (view) {
      view.classList.toggle("rai-active", view.id === "rai-view-" + name);
    });
    el("rai-chat-form").style.display = name === "chat" ? "flex" : "none";
    if (name === "cart") renderCart();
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
    }
    div.innerHTML = formatAnswer(text);
    el("rai-messages").appendChild(div);
    div.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  function ask(question) {
    if (!question.trim()) return;
    addMessage("user", question);
    state.history.push({ role: "user", content: question });
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: question, history: state.history.slice(-6) })
    }).then(function (data) {
      addMessage("assistant", data.answer);
      state.history.push({ role: "assistant", content: data.answer });
    }).catch(function (error) {
      addMessage("assistant", error.message);
    });
  }

  function renderMenu(filter) {
    if (!state.restaurant) return;
    var text = (filter || "").trim().toLowerCase();
    var items = state.restaurant.menu.filter(function (item) {
      return !text || (item.name + " " + item.category).toLowerCase().indexOf(text) !== -1;
    }).sort(function (a, b) {
      return Number(Boolean(b.popular)) - Number(Boolean(a.popular));
    }).slice(0, 40);
    el("rai-menu-list").innerHTML = items.length ? items.map(function (item, index) {
      var variants = item.variants || [];
      var price = variants.length
        ? variants.map(function (v) { return v.name + " " + money(v.price); }).join(" / ")
        : "MRP / price not added";
      var controls = variants.length
        ? '<div class="rai-row"><select id="rai-variant-' + index + '">' +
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
    }).join("") : '<p class="rai-status">No dishes match your search.</p>';

    el("rai-menu-list").querySelectorAll(".rai-add").forEach(function (addButton) {
      addButton.addEventListener("click", function () {
        var index = Number(addButton.dataset.index);
        var item = items[index];
        var variantName = el("rai-variant-" + index).value;
        var variant = item.variants.filter(function (v) { return v.name === variantName; })[0];
        var key = item.name.toLowerCase() + "|" + variantName.toLowerCase();
        if (!state.cart[key]) {
          state.cart[key] = { name: item.name, variant: variantName, price: variant.price, quantity: 0 };
        }
        state.cart[key].quantity += 1;
        updateCartCount();
        addButton.textContent = "Added ✓";
        setTimeout(function () { addButton.textContent = "Add"; }, 1200);
      });
    });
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
      return;
    }
    el("rai-cart-list").innerHTML = items.map(function (item) {
      return '<div class="rai-card"><div class="rai-row"><strong>' + esc(item.name) +
        "</strong><strong>" + money(item.lineTotal) + "</strong></div>" +
        '<div class="rai-muted">' + esc(item.variant) + " • " + money(item.price) + " each</div>" +
        '<div class="rai-row"><span>Quantity: ' + item.quantity + "</span>" +
        '<span><button type="button" class="rai-chip rai-minus" data-key="' + esc(item.key) + '">−</button> ' +
        '<button type="button" class="rai-chip rai-plus" data-key="' + esc(item.key) + '">+</button> ' +
        '<button type="button" class="rai-chip rai-remove" data-key="' + esc(item.key) + '">Remove</button></span></div></div>';
    }).join("") + '<h3>Total: ' + money(cartTotal()) + "</h3>" +
      '<p class="rai-muted">Taxes/delivery and final confirmation are as confirmed by the restaurant. No online payment is taken here.</p>';
    el("rai-cart-list").querySelectorAll(".rai-plus").forEach(function (btn) {
      btn.addEventListener("click", function () { state.cart[btn.dataset.key].quantity += 1; renderCart(); });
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
        addMessage("assistant", error.message);
      });
  }

  button.addEventListener("click", function () {
    panel.classList.toggle("rai-open");
    if (panel.classList.contains("rai-open")) loadRestaurant();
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
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        customer: {
          name: form.get("name"), phone: form.get("phone"),
          order_type: form.get("order_type"), address: form.get("address"),
          note: form.get("note")
        },
        items: cartItems().map(function (item) {
          return { name: item.name, variant: item.variant, quantity: item.quantity };
        })
      })
    }).then(function (data) {
      state.cart = {};
      renderCart();
      status.innerHTML = '<p class="rai-status">Order request placed. Order ID: <strong>' +
        esc(data.order_id) + "</strong>. Total: <strong>" + money(data.total) +
        "</strong>. The restaurant will confirm it.</p>";
    }).catch(function (error) {
      status.innerHTML = '<p class="rai-status rai-error">' + esc(error.message) + "</p>";
    });
  });
  el("rai-booking-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var form = new FormData(event.target);
    var status = el("rai-booking-status");
    api("/api/restaurants/" + encodeURIComponent(restaurantId) + "/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        customer: { name: form.get("name"), phone: form.get("phone") },
        date: form.get("date"), time: form.get("time"),
        guests: Number(form.get("guests")), note: form.get("note")
      })
    }).then(function (data) {
      status.innerHTML = '<p class="rai-status">Table booking request sent. Booking ID: <strong>' +
        esc(data.booking_id) + "</strong> for " + esc(data.date) + " at " + esc(data.time) +
        ". The restaurant will confirm it.</p>";
    }).catch(function (error) {
      status.innerHTML = '<p class="rai-status rai-error">' + esc(error.message) + "</p>";
    });
  });
})();
