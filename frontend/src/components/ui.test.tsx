import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { render } from '@testing-library/react';
import { JSDOM } from 'jsdom';
import { Pill, statusTone } from './ui';

const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'http://localhost' });
Object.assign(globalThis, {
  window: dom.window,
  document: dom.window.document,
  navigator: dom.window.navigator,
  HTMLElement: dom.window.HTMLElement,
  Node: dom.window.Node,
});

test('maps application statuses to the existing tone system', () => {
  assert.equal(statusTone('Applied'), 'sky');
  assert.equal(statusTone('Closed - Rejected'), 'rose');
  assert.equal(statusTone('Unknown'), 'slate');
});

test('renders pill content', () => {
  const view = render(<Pill tone="mint">Local</Pill>);
  assert.ok(view.getByText('Local'));
});
