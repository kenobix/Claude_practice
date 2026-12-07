import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { cases, milestones } from '../../assets/portfolio/cases.mjs';
import { categoriesEn, pageCategoriesEn, statusesEn } from '../../assets/portfolio/labels.mjs';

const catalog = JSON.parse(await readFile(new URL('../../docs/project-catalog.json', import.meta.url), 'utf8'));
const projectIds = new Set([...Object.keys(cases), ...milestones.flatMap(({ projects }) => projects)]);

// The Pages home and portfolio show these cases before rendering the catalog.
assert.ok(cases.minilm?.measurement, 'The Pages home requires the MiniLM measurement');
assert.ok(cases['kv-engine'], 'The portfolio requires the Database Engine case');

for (const id of projectIds) {
  assert.ok(Object.hasOwn(catalog.projects, id), `Missing project used by the portfolio: ${id}`);
}

for (const [field, labels] of [
  ['categories', categoriesEn],
  ['page_categories', pageCategoriesEn],
  ['statuses', statusesEn],
]) {
  for (const id of Object.keys(catalog[field])) {
    const label = labels[id];
    assert.ok(Object.hasOwn(labels, id) && typeof label === 'string' && label.trim(),
      `Missing English label for ${field}.${id}`);
  }
}
