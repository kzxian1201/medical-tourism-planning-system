// frontend/test/support/ui.mjs
// Helpers to render the real components and read their element trees.
import React from 'react';
import { readFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';

const { default: PlanSummaryDisplay } = await import('../../components/displays/PlanSummaryDisplay.tsx');
const { default: FinalizedPlanDisplay } = await import('../../components/displays/FinalizedPlanDisplay.tsx');
export const planView = await import('../../lib/planView.ts');
export { PlanSummaryDisplay, FinalizedPlanDisplay };

export const fixture = (name) => JSON.parse(readFileSync(new URL(`../fixtures/${name}`, import.meta.url), 'utf8'));

export const content = (payload) => ({ planning_type: payload.planning_type, payload });

/** Server-render PlanSummaryDisplay exactly as /plan does; throws what React throws. */
export function renderCards(payload, onSelect = () => {}) {
  return renderToStaticMarkup(React.createElement(PlanSummaryDisplay, { content: content(payload), onSelect }));
}

/** Every array of keyed elements in a component's returned tree (no rendering). */
export function keyedLists(node, out = []) {
  if (Array.isArray(node)) {
    if (node.some((el) => el && el.key != null)) out.push(node.map((el) => el?.key));
    node.forEach((el) => keyedLists(el, out));
  } else if (node && typeof node === 'object' && node.props) {
    keyedLists(node.props.children, out);
  }
  return out;
}

const textOf = (node) => Array.isArray(node) ? node.map(textOf).join('')
  : node && typeof node === 'object' ? textOf(node.props?.children) : node == null || node === false ? '' : String(node);

function find(node, pred, out = []) {
  if (Array.isArray(node)) node.forEach((n) => find(n, pred, out));
  else if (node && typeof node === 'object' && node.props) {
    if (pred(node)) out.push(node);
    find(node.props.children, pred, out);
  }
  return out;
}

// The element that carries the click: has an onClick and reads "Select This Option".
const isSelectButton = (el) => typeof el.props.onClick === 'function' && textOf(el.props.children).includes('Select This Option');

/** The option cards of PlanSummaryDisplay with their "Select This Option" button props. */
export function optionCards(payload) {
  const tree = PlanSummaryDisplay({ content: content(payload), onSelect: () => {} });
  const lists = [];
  find(tree, (el) => Array.isArray(el.props.children) && el.props.children.some((c) => c?.key != null))
    .forEach((el) => lists.push(el.props.children));
  const cards = lists[0] || [];
  return cards.map((card) => {
    const [button] = find(card, isSelectButton);
    return { key: card.key, button: button ? button.props : null };
  });
}

/** What a click on card i sends, or null when the card offers no click. */
export function clickCard(payload, i) {
  const sent = [];
  const { button } = optionCards(payload)[i];
  if (!button || button.disabled) return null;
  // Re-create with a spy: onClick closes over the onSelect passed to the component.
  const tree = PlanSummaryDisplay({ content: content(payload), onSelect: (d) => sent.push(d) });
  const cards = find(tree, (el) => Array.isArray(el.props.children) && el.props.children.some((c) => c?.key != null))[0].props.children;
  const [btn] = find(cards[i], isSelectButton);
  btn.props.onClick();
  return sent[0] ?? null;
}

const { default: HistoricalPlanCard } = await import('../../components/displays/HistoricalPlanCard.tsx');
export { HistoricalPlanCard };

/** Server-render FinalizedPlanDisplay exactly as /plan does; throws what React throws. */
export function renderPlan(plan) {
  return renderToStaticMarkup(React.createElement(FinalizedPlanDisplay, { plan, onReset: () => {} }));
}

/** Server-render one history card for a saved session. */
export function renderHistory(final_report) {
  return renderToStaticMarkup(React.createElement(HistoricalPlanCard, {
    plan: { id: 'abcdef123456', final_report }, onLoad: () => {} }));
}

/** Visible text of server-rendered markup (tags removed, entities decoded, whitespace collapsed). */
export const visibleText = (html) => html.replace(/<[^>]+>/g, ' ')
  .replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;/g, "'")
  .replace(/\s+/g, ' ').trim();
