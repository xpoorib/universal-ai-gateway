import {test} from 'node:test';
import assert from 'node:assert/strict';
import {escapeHTML,parseSSE,formatNumber} from '../apps/web/utils.mjs';
test('escape untrusted provider and user labels',()=>assert.equal(escapeHTML('<script>"&\''),'&lt;script&gt;&quot;&amp;&#39;'));
test('parse chunks and retain partial frames',()=>{const parsed=parseSSE('data: {"choices":[]}\n\ndata: {"part');assert.deepEqual(parsed.events,[{choices:[]}]);assert.equal(parsed.remainder,'data: {"part');});
test('SSE completion marker and CRLF',()=>assert.deepEqual(parseSSE('data: [DONE]\r\n\r\n').events,[null]));
test('format actual request counts',()=>assert.equal(formatNumber(12345),'12,345'));
