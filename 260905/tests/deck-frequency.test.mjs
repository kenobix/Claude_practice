import assert from "node:assert/strict";
import test from "node:test";
globalThis.document = { documentElement: {} };
globalThis.getComputedStyle = () => ({ getPropertyValue: () => "" });
const { orderDeck } = await import("../js/deck.js");
const { getCards, getDueCards, importSet, initStore, setFilter } = await import("../js/store.js");

const deck = {
  id: "bookkeeping",
  cards: [
    { front: "High", back: "A", unit: "Unit 1", frequency: "high" },
    { front: "Medium", back: "B", unit: "Unit 1", frequency: "medium" },
    { front: "Low", back: "C", unit: "Unit 2", frequency: "low" },
    { front: "Unrated", back: "D", unit: "Unit 2" },
  ],
};
const legacy = {
  id: "stored-id", front: "High", back: "Edited answer", unit: "Unit 1",
  setId: "bookkeeping", reviewCount: 3, stability: 5, dueAt: 1,
};

function useStorage(initial) {
  let stored = initial ? JSON.stringify({ cards: initial }) : null;
  globalThis.localStorage = {
    getItem: () => stored,
    setItem: (_, value) => { stored = value; },
  };
}

test("restores source frequency on older cards without replacing review history", () => {
  const manual = { ...legacy, id: "manual", setId: null };
  const edited = { ...legacy, id: "edited", front: "User edited question" };
  useStorage([legacy, manual, edited]);
  initStore([]);
  assert.equal(getCards()[0].frequency, undefined);
  initStore([deck]);
  assert.deepEqual(getCards(), [{ ...legacy, frequency: "high" }, manual, edited]);
  setFilter("bookkeeping");
  assert.deepEqual(getDueCards().map((card) => card.id), ["stored-id", "edited"]);
  assert.deepEqual(orderDeck(getCards(), "high", "frequency").map((card) => card.id), ["stored-id"]);
  assert.deepEqual(orderDeck(getCards(), "none", "due").map((card) => card.id), ["edited"]);
  setFilter("");
});

test("imports and seeds frequency, filters without altering the review queue", () => {
  useStorage([]);
  initStore([deck]);
  assert.deepEqual(importSet("bookkeeping"), { added: 4, skipped: 0 });
  assert.deepEqual(importSet("bookkeeping"), { added: 0, skipped: 4 });
  const names = (cards) => cards.map((card) => card.front);
  assert.deepEqual(names(orderDeck(getCards(), "", "frequency")), ["High", "Medium", "Low", "Unrated"]);
  assert.deepEqual(names(orderDeck(getCards(), "medium", "due")), ["Medium"]);
  assert.deepEqual(names(orderDeck(getCards(), "none", "frequency")), ["Unrated"]);
  assert.equal(getDueCards().length, 4);
  useStorage(null);
  initStore([deck]);
  assert.deepEqual(names(orderDeck(getCards(), "low", "due")), ["Low"]);
});

test("frequency ties use the due date and unknown metadata remains untagged", () => {
  const cards = [
    { frequency: "high", dueAt: 30 }, { frequency: "unknown", dueAt: 1 },
    { frequency: "high", dueAt: 20 }, { dueAt: 2 },
  ];
  assert.deepEqual(orderDeck(cards, "", "frequency").map((c) => c.dueAt), [20, 30, 1, 2]);
  assert.deepEqual(orderDeck(cards, "none", "due").map((c) => c.dueAt), [1, 2]);
  assert.deepEqual(cards.map((c) => c.dueAt), [30, 1, 20, 2]);
});
