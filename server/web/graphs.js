"use strict";

// Line graphs of the last two minutes for the Status page. History is collected
// even while a graph is off, so switching it on shows what already happened.
// Uses rate() from settings.js.
const graphs = (() => {
  const POINTS = 60;  // one every 2 s
  const WIDTH = 300, HEIGHT = 80;
  const SVG = "http://www.w3.org/2000/svg";
  const history = { network: new Map(), usb: new Map() };
  const shown = {};

  function make(tag, attributes = {}, namespace) {
    const element = namespace ? document.createElementNS(namespace, tag) : document.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  }

  function chart({ title, names, samples }) {
    const box = make("figure", { class: "graph" });
    const heading = make("figcaption");
    heading.append(Object.assign(make("strong"), { textContent: title }));
    names.forEach((name, i) => heading.append(
      Object.assign(make("span", { class: `key series-${i + 1}` }), { textContent: name })));

    const top = Math.max(1000, ...samples.flat()) * 1.1;
    const x = (i) => WIDTH * (i + POINTS - samples.length) / (POINTS - 1);
    const y = (value) => HEIGHT - 2 - (HEIGHT - 4) * value / top;
    const svg = make("svg", { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, preserveAspectRatio: "none",
                              role: "img", "aria-label": `${title}: ${names.join(" and ")}` }, SVG);
    for (const at of [2, HEIGHT / 2, HEIGHT - 2]) {
      svg.append(make("line", { class: "grid", x1: 0, x2: WIDTH, y1: at, y2: at }, SVG));
    }
    names.forEach((_, s) => svg.append(make("polyline", {
      class: `series-${s + 1}`,
      points: samples.map((v, i) => `${x(i)},${y(v[s])}`).join(" "),
    }, SVG)));
    const cursor = make("line", { class: "cursor", y1: 0, y2: HEIGHT, visibility: "hidden" }, SVG);
    svg.append(cursor);

    const scale = Object.assign(make("small"), { textContent: `Top: ${rate(top)}` });
    const foot = make("small", { class: "axis" });
    foot.append(Object.assign(make("span"), { textContent: "2 min ago" }),
                Object.assign(make("span"), { textContent: "now" }));
    box.append(heading, scale, svg, foot);
    return { box, svg, cursor, samples, names, x, scale, top };
  }

  // Which moment the mouse is over, kept while the graph is redrawn.
  let hover = null;

  function read(graph) {
    const i = hover.index - (POINTS - graph.samples.length);
    if (i < 0) return;
    graph.cursor.setAttribute("x1", graph.x(i));
    graph.cursor.setAttribute("x2", graph.x(i));
    graph.cursor.setAttribute("visibility", "visible");
    const ago = (graph.samples.length - 1 - i) * 2;
    graph.scale.textContent = `${ago ? `${ago} s ago` : "Now"}: `
      + graph.names.map((name, s) => `${name} ${rate(graph.samples[i][s])}`).join(", ");
  }

  function draw(group) {
    const target = document.getElementById(`${group}-graphs`);
    target.hidden = !shown[group];
    if (!shown[group]) return;
    target.replaceChildren(...[...history[group]].map(([key, data]) => {
      const graph = chart(data);
      graph.svg.onpointermove = (e) => {
        const box = graph.svg.getBoundingClientRect();
        hover = { key: `${group}:${key}`,
                  index: Math.round((e.clientX - box.left) / box.width * (POINTS - 1)) };
        read(graph);
      };
      graph.svg.onpointerleave = () => { hover = null; draw(group); };
      if (hover?.key === `${group}:${key}`) read(graph);
      return graph.box;
    }));
  }

  for (const button of document.querySelectorAll("[data-graph]")) {
    const group = button.dataset.graph;
    try { shown[group] = localStorage.getItem(`graph-${group}`) === "on"; } catch { /* off */ }
    const label = () => {
      button.textContent = shown[group] ? "Hide graph" : "Show graph";
      button.setAttribute("aria-pressed", !!shown[group]);
    };
    button.onclick = () => {
      shown[group] = !shown[group];
      try { localStorage.setItem(`graph-${group}`, shown[group] ? "on" : "off"); } catch { /* not kept */ }
      label();
      draw(group);
    };
    label();
  }

  // items: [{ key, title, names, values }], values in bytes per second.
  return function add(group, items) {
    const next = new Map();
    for (const { key, title, names, values } of items) {
      const samples = history[group].get(key)?.samples ?? [];
      next.set(key, { title, names, samples: [...samples, values].slice(-POINTS) });
    }
    history[group] = next;  // ports and computers that went away are forgotten
    draw(group);
  };
})();
