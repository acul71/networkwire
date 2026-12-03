(() => {
  const stage = document.getElementById("stage");
  const wiresSvg = document.getElementById("wires");
  const statusEl = document.getElementById("status-chips");
  const liveChip = document.getElementById("live-chip");

  let state = { peers: [], links: [], ports: [], peer_id: null };
  let positions = {};
  let dragWire = null;
  let selectedLink = null;

  function shortId(id) {
    if (!id) return "?";
    return id.length > 18 ? id.slice(0, 10) + "…" + id.slice(-6) : id;
  }

  function layoutDefaults(peers, selfId) {
    const w = stage.clientWidth || 800;
    const h = stage.clientHeight || 500;
    const ordered = [...peers].sort((a, b) => {
      if (a.peer_id === selfId) return -1;
      if (b.peer_id === selfId) return 1;
      return String(a.peer_id).localeCompare(String(b.peer_id));
    });
    ordered.forEach((p, i) => {
      if (positions[p.peer_id]) return;
      const col = i % 3;
      const row = Math.floor(i / 3);
      positions[p.peer_id] = {
        x: 40 + col * Math.min(280, w / 3),
        y: 40 + row * 200,
      };
    });
    // include self even if alone
    if (selfId && !positions[selfId]) {
      positions[selfId] = { x: 40, y: 40 };
    }
  }

  function setStatus(data) {
    statusEl.innerHTML = "";
    const chips = [
      ["peer", shortId(data.peer_id)],
      ["trust", data.trust_mode || "?"],
      ["mode", data.connect_mode || "?"],
      ["ver", String(data.topology_version ?? 0)],
    ];
    chips.forEach(([k, v]) => {
      const s = document.createElement("span");
      s.className = "chip";
      s.textContent = k + " " + v;
      statusEl.appendChild(s);
    });
  }

  function portSide(port) {
    const d = (port.direction || "").toLowerCase();
    if (d === "in" || d === "sink") return "in";
    if (d === "out" || d === "source") return "out";
    // drivers: tcp-out / udp-out are provider (remote out)
    const drv = (port.driver || "").toLowerCase();
    if (drv.includes("out")) return "out";
    if (drv.includes("in")) return "in";
    return "out";
  }

  function render(data) {
    state = data;
    setStatus(data);
    const selfId = data.peer_id;
    const peers = [...(data.peers || [])];
    // ensure local node card
    if (selfId && !peers.some((p) => p.peer_id === selfId)) {
      peers.unshift({
        peer_id: selfId,
        node_name: data.node_name || "local",
        ports: data.ports || [],
        connected: true,
      });
    } else if (selfId) {
      peers.forEach((p) => {
        if (p.peer_id === selfId) {
          p.ports = data.ports || p.ports || [];
          p.node_name = data.node_name || p.node_name;
        }
      });
    }
    layoutDefaults(peers, selfId);

    stage.querySelectorAll(".pc").forEach((n) => n.remove());
    peers.forEach((p) => {
      const pos = positions[p.peer_id] || { x: 40, y: 40 };
      const el = document.createElement("article");
      el.className = "pc" + (p.peer_id === selfId ? " local" : "");
      el.dataset.peer = p.peer_id;
      el.style.left = pos.x + "px";
      el.style.top = pos.y + "px";
      el.innerHTML =
        '<span class="badge' +
        (p.peer_id === selfId ? " local" : "") +
        '">' +
        (p.peer_id === selfId ? "LOCAL" : "PEER") +
        "</span>" +
        '<p class="name">' +
        (p.node_name || "node") +
        "</p>" +
        '<div class="meta">' +
        shortId(p.peer_id) +
        "</div>";
      const portsBox = document.createElement("div");
      portsBox.className = "ports";
      const ports = p.ports || [];
      if (!ports.length) {
        const empty = document.createElement("div");
        empty.className = "meta";
        empty.textContent = "(no ports)";
        portsBox.appendChild(empty);
      }
      ports.forEach((port) => {
        const side = portSide(port);
        const row = document.createElement("div");
        row.className = "port " + side;
        row.dataset.peer = p.peer_id;
        row.dataset.port = port.port_id;
        row.dataset.side = side;
        const anchor = document.createElement("span");
        anchor.className = "anchor";
        anchor.title = side === "out" ? "drag to link" : "drop target / local bind";
        const label = document.createElement("span");
        label.className = "label";
        label.textContent =
          port.port_id + (port.driver ? " · " + port.driver : "");
        row.appendChild(anchor);
        row.appendChild(label);
        if (side === "out" && p.peer_id !== selfId) {
          anchor.addEventListener("pointerdown", (ev) => startDrag(ev, row));
        }
        if (side === "out" && p.peer_id === selfId) {
          // local outs are informational; still allow drag for completeness
          anchor.addEventListener("pointerdown", (ev) => startDrag(ev, row));
        }
        portsBox.appendChild(row);
      });
      // local bind drop target on local card
      if (p.peer_id === selfId) {
        const bind = document.createElement("div");
        bind.className = "port in";
        bind.dataset.peer = selfId;
        bind.dataset.port = "__local_bind__";
        bind.dataset.side = "in";
        bind.innerHTML =
          '<span class="anchor" title="drop here to bind tcp:127.0.0.1:0"></span>' +
          '<span class="label">local bind</span>';
        portsBox.appendChild(bind);
      }
      el.appendChild(portsBox);
      enableCardDrag(el, p.peer_id);
      stage.appendChild(el);
    });
    drawWires();
  }

  function enableCardDrag(el, peerId) {
    let ox = 0,
      oy = 0,
      sx = 0,
      sy = 0;
    el.addEventListener("pointerdown", (ev) => {
      if (ev.target.closest(".anchor")) return;
      ox = positions[peerId].x;
      oy = positions[peerId].y;
      sx = ev.clientX;
      sy = ev.clientY;
      el.setPointerCapture(ev.pointerId);
      const move = (e) => {
        positions[peerId] = {
          x: Math.max(8, ox + (e.clientX - sx)),
          y: Math.max(8, oy + (e.clientY - sy)),
        };
        el.style.left = positions[peerId].x + "px";
        el.style.top = positions[peerId].y + "px";
        drawWires();
        if (dragWire) updatePreview(e);
      };
      const up = () => {
        el.releasePointerCapture(ev.pointerId);
        el.removeEventListener("pointermove", move);
        el.removeEventListener("pointerup", up);
      };
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerup", up);
    });
  }

  function anchorCenter(el) {
    const sr = stage.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    return {
      x: r.left + r.width / 2 - sr.left,
      y: r.top + r.height / 2 - sr.top,
    };
  }

  function curve(p1, p2) {
    const mx = (p1.x + p2.x) / 2;
    return `M ${p1.x} ${p1.y} C ${mx} ${p1.y}, ${mx} ${p2.y}, ${p2.x} ${p2.y}`;
  }

  function drawWires() {
    const sr = stage.getBoundingClientRect();
    wiresSvg.setAttribute("viewBox", `0 0 ${sr.width} ${sr.height}`);
    // keep preview if any
    const preview = wiresSvg.querySelector(".preview");
    wiresSvg.innerHTML = "";
    if (preview) wiresSvg.appendChild(preview);
    (state.links || []).forEach((lnk) => {
      const remoteRow = stage.querySelector(
        `.port[data-peer="${CSS.escape(lnk.remote_peer)}"][data-port="${CSS.escape(lnk.remote_port)}"] .anchor`
      );
      const localCard = stage.querySelector(
        `.pc[data-peer="${CSS.escape(state.peer_id)}"]`
      );
      const localAnchor =
        localCard &&
        localCard.querySelector('.port[data-port="__local_bind__"] .anchor');
      if (!remoteRow || !localAnchor) return;
      const p1 = anchorCenter(remoteRow);
      const p2 = anchorCenter(localAnchor);
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", curve(p1, p2));
      path.setAttribute(
        "class",
        "wire" + (selectedLink === lnk.link_id ? " selected" : "")
      );
      path.dataset.linkId = lnk.link_id;
      path.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectedLink = lnk.link_id;
        drawWires();
      });
      path.addEventListener("dblclick", (ev) => {
        ev.stopPropagation();
        unlink(lnk.link_id);
      });
      wiresSvg.appendChild(path);
    });
  }

  function startDrag(ev, row) {
    ev.preventDefault();
    ev.stopPropagation();
    row.classList.add("dragging");
    const anchor = row.querySelector(".anchor");
    const p0 = anchorCenter(anchor);
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("class", "wire preview");
    path.setAttribute("d", curve(p0, p0));
    wiresSvg.appendChild(path);
    dragWire = {
      peer: row.dataset.peer,
      port: row.dataset.port,
      path,
      row,
    };
    const move = (e) => updatePreview(e);
    const up = async (e) => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      row.classList.remove("dragging");
      path.remove();
      const target = document.elementFromPoint(e.clientX, e.clientY);
      const drop = target && target.closest(".port.in, .port[data-port='__local_bind__']");
      const src = dragWire;
      dragWire = null;
      if (!src) return;
      if (drop && drop.dataset.peer === state.peer_id) {
        await createLink(src.peer, src.port);
      }
      drawWires();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  function updatePreview(e) {
    if (!dragWire) return;
    const anchor = dragWire.row.querySelector(".anchor");
    const p0 = anchorCenter(anchor);
    const sr = stage.getBoundingClientRect();
    const p1 = { x: e.clientX - sr.left, y: e.clientY - sr.top };
    dragWire.path.setAttribute("d", curve(p0, p1));
  }

  async function createLink(peer, port) {
    const target = peer + ":" + port;
    const res = await fetch("/api/link", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ target, local: "tcp:127.0.0.1:0" }),
    });
    if (!res.ok) {
      const t = await res.text();
      liveChip.textContent = "link error";
      liveChip.className = "chip warn";
      console.warn("link failed", t);
      return;
    }
    // WS will refresh; also poll once
    try {
      render(await (await fetch("/api/topology")).json());
    } catch (_) {}
  }

  async function unlink(linkId) {
    await fetch("/api/unlink", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ link_id: linkId }),
    });
    selectedLink = null;
    try {
      render(await (await fetch("/api/topology")).json());
    } catch (_) {}
  }

  document.addEventListener("keydown", (ev) => {
    if ((ev.key === "Delete" || ev.key === "Backspace") && selectedLink) {
      unlink(selectedLink);
    }
  });
  window.addEventListener("resize", drawWires);

  function connectWs() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(proto + "//" + location.host + "/ws/topology");
    ws.onopen = () => {
      liveChip.textContent = "ws live";
      liveChip.className = "chip live";
    };
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.error) {
          liveChip.textContent = data.error;
          liveChip.className = "chip warn";
          return;
        }
        render(data);
      } catch (e) {
        console.warn(e);
      }
    };
    ws.onclose = () => {
      liveChip.textContent = "ws reconnect…";
      liveChip.className = "chip warn";
      setTimeout(connectWs, 1200);
    };
    ws.onerror = () => ws.close();
  }

  // HTTP fallback until WS connects
  fetch("/api/topology")
    .then((r) => r.json())
    .then(render)
    .catch(() => {
      liveChip.textContent = "offline";
      liveChip.className = "chip warn";
    });
  connectWs();
})();
