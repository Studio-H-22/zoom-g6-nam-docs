"use strict";

const presets = [
  { name: "A2 test", model: true, enabled: true, input: 0, output: 0 },
  { name: "Dry control", model: true, enabled: false, input: 0, output: 0 },
];
const panels = {
  input: ["Input level", "Gain before NAM"],
  output: ["Output level", "Gain at the end of the chain"],
};
const byId = id => document.getElementById(id);
const detail = byId("detail");
const chooser = byId("chooser");
const interactive = [byId("preset"), document.querySelector(".signal"), detail];
const nodes = [...document.querySelectorAll(".node")];
let presetIndex = 0;
let state = { ...presets[presetIndex] };
let selected = "nam";
let chooserMode = "";
let returnFocus;

const level = value => (value > 0 ? "+" : "") + value + " dB";

function render(focusId) {
  byId("preset-index").textContent = String(presetIndex + 1).padStart(2, "0");
  byId("preset-name").textContent = presets[presetIndex].name;
  byId("input-level").textContent = level(state.input);
  byId("output-level").textContent = level(state.output);
  byId("amp-state").textContent = state.enabled ? "Active" : "Bypass";
  document.querySelector(".amp").classList.toggle("bypassed", !state.enabled);
  for (const node of nodes) node.setAttribute("aria-pressed", node.dataset.panel === selected);

  if (selected === "nam") {
    detail.innerHTML = `<div class="details-text">
      <strong>${state.model ? "A2 Lite" : "Empty slot"}</strong>
      <small>${state.model ? "NAM reference · 48 kHz" : "Select a model"}</small></div>
      <div class="actions">
      <button type="button" id="bypass" class="control" aria-pressed="${!state.enabled}" ${state.model ? "" : "disabled"}>Bypass</button>
      <button type="button" id="model" class="control primary">Model</button></div>`;
    byId("bypass").onclick = () => {
      state.enabled = !state.enabled;
      render("bypass");
    };
    byId("model").onclick = event => openChooser("model", event.currentTarget.id);
  } else if (selected === "cab") {
    detail.innerHTML = '<div class="details-text"><strong>Cabinet</strong><small>Planned IR block</small></div>';
  } else {
    const [title, description] = panels[selected];
    detail.innerHTML = `<div class="details-text"><strong>${title}</strong><small>${description}</small></div>
      <div class="actions"><button type="button" id="decrease" class="control" aria-label="Decrease gain">−</button>
      <strong aria-live="polite" id="level">${level(state[selected])}</strong>
      <button type="button" id="increase" class="control" aria-label="Increase gain">+</button></div>`;
    const change = delta => {
      state[selected] = Math.min(12, Math.max(-24, state[selected] + delta));
      byId("level").textContent = level(state[selected]);
      byId(selected + "-level").textContent = level(state[selected]);
    };
    byId("decrease").onclick = () => change(-1);
    byId("increase").onclick = () => change(1);
  }
  if (focusId) byId(focusId)?.focus();
}

function openChooser(mode, focusId) {
  chooserMode = mode;
  returnFocus = focusId;
  const choosingPreset = mode === "preset";
  const choices = choosingPreset ? presets.map(preset => preset.name) : ["A2 Lite reference", "Empty slot"];
  const current = choosingPreset ? presetIndex : Number(!state.model);
  chooser.innerHTML = `<header><h2>${choosingPreset ? "Presets" : "Models"}</h2>
    <button type="button" id="close" class="control" aria-label="Close">×</button></header>
    ${choices.map((name, index) => `<button type="button" class="choice" aria-pressed="${index === current}">${name}</button>`).join("")}`;
  for (const part of interactive) part.inert = true;
  chooser.hidden = false;
  byId("close").onclick = closeChooser;
  const options = [...chooser.querySelectorAll(".choice")];
  options.forEach((option, index) => option.onclick = () => {
    if (choosingPreset) {
      presetIndex = index;
      state = { ...presets[index] };
      selected = "nam";
    } else {
      const changed = state.model !== (index === 0);
      state.model = index === 0;
      if (changed) state.enabled = state.model;
    }
    closeChooser();
  });
  options[current].focus();
}

function closeChooser() {
  if (!chooserMode) return;
  chooserMode = "";
  chooser.hidden = true;
  for (const part of interactive) part.inert = false;
  render(returnFocus);
}

nodes.forEach(node => node.onclick = () => {
  selected = node.dataset.panel;
  render();
});
byId("preset").onclick = () => openChooser("preset", "preset");
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && chooserMode) closeChooser();
});
render();
