(() => {
  // <define:__ACTIVITIES__>
  var define_ACTIVITIES_default = ["ride/run", "ride/rescue", "ride/takeover", "ride/air", "ride/money", "ride/palace", "ride/hands", "ride/stunts"];

  // <define:__DESTINATIONS__>
  var define_DESTINATIONS_default = [{ id: "city", title: "San Francisco", hint: "Drive down the hills. Open the glider or sail from the harbor.", group: "Six ports" }, { id: "jin", title: "Jin Lake", hint: "Walk with Xia and Qing or fly over the wedding islands.", group: "Six ports" }, { id: "hands", title: "Between Our Hands", hint: "Row under the bridge. Go ashore to ring the bell.", group: "Six ports" }, { id: "undertow", title: "West Wharf", hint: "Drop the car. Ride the whale to the bell.", group: "Six ports" }, { id: "fetch", title: "Lantern Court", hint: "Help Bao jump through the opening from the bell.", group: "Six ports" }, { id: "fair", title: "Sky Market", hint: "Visit the four festival stalls in the sky.", group: "Six ports" }, { id: "fair/tidefold", title: "Tidefold", hint: "Pull a red tab. Hold left or right to steer to Pip.", group: "Boat house" }, { id: "fair/undertow", title: "Undertow", hint: "Set the power. Launch onto the whale.", group: "Boat house" }, { id: "fair/lowwater", title: "Low Water", hint: "Crush the taxi. Jump off its roof and ring the bell.", group: "Boat house" }, { id: "fair/ferry", title: "Last Ferry", hint: "Hold the plank. Let go in the green band.", group: "Boat house" }, { id: "fair/ducklings", title: "Mind the Gap", hint: "Steer the tug under the bridge. Save five ducklings.", group: "Boat house" }, { id: "fair/sunthief", title: "Sunthief", hint: "Draw with light and call the whale.", group: "Boat house" }, { id: "fair/nightball", title: "Nightball", hint: "Serve. Tap as the bright ring closes around the sun.", group: "Ball court" }, { id: "fair/skyspine", title: "Skyspine", hint: "Steer the bike. Jump through the high rings.", group: "Ball court" }, { id: "fair/redline", title: "The Red Line", hint: "Hold to rise. Let go to dive. Catch the red scarf.", group: "Ball court" }, { id: "fair/dryrun", title: "Dry Run", hint: "Drag the board through four holes in the rain.", group: "Ball court" }, { id: "fair/lantern", title: "Lantern", hint: "Pick a rival. Hold and drag to beat their time.", group: "Ball court" }, { id: "fair/oneseed", title: "One Seed", hint: "Cut the wedding cake. Help the ants cross the gap.", group: "Story garden" }, { id: "fair/thirtythird", title: "The Thirty-Third", hint: "Hold to raise the choir. Release as the guard turns.", group: "Story garden" }, { id: "fair/tea", title: "A Thousand Years of Tea", hint: "Trace a seam in the bowl. Fire it and follow the water.", group: "Story garden" }, { id: "fair/warmhands", title: "Warm Hands", hint: "Rub the frost off the glowing mitten.", group: "Story garden" }, { id: "fair/reddress", title: "Red Dress", hint: "Aim the ruby to put out the guards\u2019 lights.", group: "Story garden" }, { id: "fair/onetake", title: "One More Take", hint: "Launch the bike. Catch your own jump with the truck.", group: "Story garden" }, { id: "fair/moon", title: "Moon on a String", hint: "Pull the red cord until the moon touches the star.", group: "Cloud tower" }, { id: "fair/pileup", title: "The Pileup", hint: "Set the tilt and drop a car to make a ramp.", group: "Cloud tower" }, { id: "fair/tincircus", title: "Tin Circus", hint: "Choose a speed. Jump from the roof onto the drum.", group: "Cloud tower" }, { id: "fair/fetch", title: "One Brick Short", hint: "Catch the dog midair. Slide up and release to jump.", group: "Cloud tower" }, { id: "fair/understudy", title: "Understudy", hint: "Tap once to spring the net under the falling actor.", group: "Cloud tower" }, { id: "fair/sunseed", title: "Sunseed", hint: "Drag back and release to roll Pip home.", group: "Cloud tower" }, { id: "homebound", title: "Homebound", hint: "Catch the red scarf. Pick a gate for Bao.", group: "Excursions" }, { id: "soundings", title: "Soundings", hint: "Throw the ball. Change the wall and see how Bao lands.", group: "Excursions" }, { id: "coast", title: "Low Water \xB7 Coast", hint: "Ring the lighthouse bell. Take the wave to Soundings.", group: "Excursions" }, { id: "breach", title: "Breach", hint: "Ride the mountain clouds.", group: "Excursions" }];

  // <define:__SHOWS__>
  var define_SHOWS_default = ["tidefold", "undertow", "lowwater", "ferry", "ducklings", "sunthief", "nightball", "skyspine", "redline", "dryrun", "lantern", "oneseed", "thirtythird", "tea", "warmhands", "reddress", "onetake", "moon", "pileup", "tincircus", "fetch", "understudy", "sunseed"];

  // <define:__WINDOWS__>
  var define_WINDOWS_default = ["city", "jin", "hands", "undertow", "fetch", "fair", "fair/tidefold", "fair/undertow", "fair/lowwater", "fair/ferry", "fair/ducklings", "fair/sunthief", "fair/nightball", "fair/skyspine", "fair/redline", "fair/dryrun", "fair/lantern", "fair/oneseed", "fair/thirtythird", "fair/tea", "fair/warmhands", "fair/reddress", "fair/onetake", "fair/moon", "fair/pileup", "fair/tincircus", "fair/fetch", "fair/understudy", "fair/sunseed", "homebound", "soundings", "coast", "breach", "ride/run", "ride/rescue", "ride/takeover", "ride/air", "ride/money", "ride/palace", "ride/hands", "ride/stunts"];

  // line/kite.mjs
  function discoveries(slots, stamps) {
    const wing = stamps.includes("hands/wing");
    const whale = stamps.includes("city/whale");
    const prize = slots.some((slot) => stamps.includes("fair/" + slot));
    return { wing, whale, prize, gold: wing && whale && prize };
  }
  function homecoming(slots, stamps) {
    const { wing, gold } = discoveries(slots, stamps);
    if (wing && !stamps.includes("line/tern")) stamps.push("line/tern");
    if (gold && !stamps.includes("line/dawn")) stamps.push("line/dawn");
  }

  // line/guest.mjs
  var params = new URLSearchParams(location.search);
  var envelope = params.get("nightline");
  var here = document.currentScript.dataset.door;
  var send = (kind, data = {}) => parent.postMessage({ line: 1, kind, ...data }, window.location.protocol === 'file:' ? '*' : window.location.origin);
  var clone = (value) => {
    try {
      return value == null ? null : JSON.parse(JSON.stringify(value));
    } catch {
      return null;
    }
  };
  function captureList() {
    const active = /* @__PURE__ */ new Map();
    const hold = (e) => active.set(e.pointerId, e.target);
    const forget = (e) => {
      if (active.get(e.pointerId) === e.target) active.delete(e.pointerId);
    };
    for (const event of ["pointerdown", "gotpointercapture"]) addEventListener(event, hold, true);
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) addEventListener(event, forget, true);
    return () => {
      for (const [id, target] of active) if (target.hasPointerCapture?.(id)) target.releasePointerCapture(id);
      active.clear();
    };
  }
  function play({ arrival, passport }) {
    // The envelope is URL input: coerce passport to the shape visit/earn/checkpoint use.
    if (!passport || typeof passport !== "object" || Array.isArray(passport)) passport = { visited: [], stamps: [], hands: 0 };
    if (!Array.isArray(passport.visited)) passport.visited = [];
    if (!Array.isArray(passport.stamps)) passport.stamps = [];
    if (!Number.isInteger(passport.hands) || passport.hands < 0 || passport.hands > 31) passport.hands = 0;
    const release = captureList();
    const doors = define_DESTINATIONS_default;
    const destinations = doors.filter((d) => d.id !== arrival.route);
    function checkpoint(obj) {
      const value = clone(obj);
      if (!value) return;
      if (here === "city") passport.city = value;
      if (here === "jin" && value.ticket) passport.ticket = value.ticket;
      if (here === "hands") { const h = value.hands; passport.hands |= Number.isInteger(h) && h >= 0 && h <= 31 ? h : 0; }
      send("checkpoint", { value });
    }
    function visit(id) {
      if (!define_ACTIVITIES_default.includes(id) || passport.visited.includes(id)) return false;
      passport.visited.push(id);
      send("visit", { id });
      return true;
    }
    function earn(stamp) {
      if (passport.stamps.includes(stamp)) return false;
      passport.stamps.push(stamp);
      homecoming(define_SHOWS_default, passport.stamps);
      send("earned", { stamp });
      return true;
    }
    function travel(id, value, door, transfer) {
      if (!doors.some((d) => d.id === id)) return false;
      release();
      send("travel", { id, value: clone(value), door, transfer });
      return true;
    }
    function open(value, door) {
      release();
      send("map", { value: clone(value), door });
      return true;
    }
    const api = { version: 1, shows: define_SHOWS_default, windows: define_WINDOWS_default, posters: window.nightLinePosters, destinations, arrival, passport, checkpoint, visit, earn, travel, open };
    window.astraVoyage = api;
    if (here === "city" && arrival.from) document.body.dataset.arrival = "port";
    if (here === "hands") skiff(api);
    if (here === "homebound") train(api);
    send("start", { id: arrival.route });
  }
  function train(v) {
    document.addEventListener("click", (event) => {
      const a = event.target.closest?.("a[href]");
      if (!a) return;
      const to = new URL(a.href);
      if (!to.pathname.endsWith("/Start.html")) return;
      const race = to.searchParams.get("k");
      event.preventDefault();
      if (!race) {
        v.travel("fair", null, "platform");
        return;
      }
      const game = to.searchParams.get("game");
      v.travel(game === "fetch" ? "fetch" : "jin", null, "platform", { race, game });
    }, true);
  }
  function skiff(v) {
    const link = document.querySelector("#passage");
    const ferry = window.lakeFerry;
    if (!link || !ferry) return;
    const mooring = "saves/mooring";
    let seat = v.arrival.skiff, previous = "";
    const marks = () => +new URL(link.href).searchParams.get("hands") || 0;
    const record = () => ({ hands: marks(), skiff: seat });
    window.lakeFerry = {
      get(keep, name) {
        if (name !== mooring) return ferry.get(keep, name);
        const value = ferry.get(seat ? { get: () => JSON.stringify(seat) } : keep, name);
        const { whale, prize } = discoveries(v.shows, v.passport.stamps);
        if (!whale || !prize) return value;
        return JSON.stringify({ ...JSON.parse(value || "{}"), dawn: true });
      },
      set(keep, name, text) {
        ferry.set(keep, name, text);
        if (name !== mooring || previous === text) return;
        previous = text;
        seat = JSON.parse(ferry.get(keep, name));
        v.checkpoint(record());
      }
    };
    link.addEventListener("click", (event) => {
      event.preventDefault();
      v.travel("jin", record(), "pier");
    });
    const button = document.createElement("button");
    button.id = "other-shores";
    button.textContent = "World map";
    const style = document.createElement("style");
    style.textContent = "body.visitor{--bar:calc(44px + env(safe-area-inset-top,0px))}#passage{right:112px}#stamped{display:none}#other-shores{position:fixed;inset:0 0 auto auto;height:var(--bar);padding:env(safe-area-inset-top,0px) env(safe-area-inset-right,0px) 0 0;width:112px;font:600 14px system-ui;color:#ffe4ad;background:#132844;border:0;border-bottom:1px solid #e6ac6152;cursor:pointer;z-index:5}#other-shores:focus-visible{outline:2px solid gold;outline-offset:-3px}";
    document.head.append(style);
    document.body.append(button);
    button.onclick = () => v.open(record(), "pier");
  }
  if (window !== parent) {
    let arrival = null;
    if (envelope) {
      try { arrival = JSON.parse(envelope); } catch { arrival = null; }
    }
    if (arrival && typeof arrival === "object" && !Array.isArray(arrival) && arrival.arrival && typeof arrival.arrival === "object" && !Array.isArray(arrival.arrival)) play(arrival);
    else send("start", { id: here, search: location.search, hash: location.hash });
    window.addEventListener("load", () => send("loaded", { title: document.title }), { once: true });
  }
})();
