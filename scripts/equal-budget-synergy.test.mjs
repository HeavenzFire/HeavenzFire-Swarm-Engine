import test from 'node:test';
import assert from 'node:assert/strict';
import {extractJson,canonical,scoreOutput,modeVote,wilson,exactMcNemar,holmAdjust,TASKS,MODELS} from './equal-budget-synergy.mjs';

test('benchmark has fixed, nonempty tasks and three declared model variants',()=>{
  assert.equal(TASKS.length,12); assert.equal(MODELS.length,3);
  assert.equal(new Set(TASKS.map(x=>x.id)).size,TASKS.length);
});
test('JSON extraction and canonicalization are deterministic',()=>{
  assert.deepEqual(extractJson('answer: {"b":2,"a":1}'),{b:2,a:1});
  assert.equal(canonical({b:2,a:1}),canonical({a:1,b:2}));
});
test('objective scoring rejects missing and extra fields',()=>{
  assert.equal(scoreOutput('{"answer":42}',{answer:42}).exact,true);
  assert.equal(scoreOutput('{"answer":42,"extra":1}',{answer:42}).exact,false);
  assert.equal(scoreOutput('not json',{answer:42}).exact,false);
});
test('modal aggregator selects the deterministic majority',()=>{
  const rows=[{model:'qwen',parsed:{answer:42}},{model:'llama',parsed:{answer:42}},{model:'gemma',parsed:{answer:41}}];
  assert.deepEqual(modeVote(rows).parsed,{answer:42});
});
test('modal aggregator applies deterministic Qwen tie break',()=>{
  const rows=[{model:'qwen',parsed:{answer:42}},{model:'llama',parsed:{answer:41}}];
  assert.equal(modeVote(rows,'qwen').model,'qwen');
});
test('Wilson interval contains observed proportion',()=>{
  const x=wilson(8,12); assert.ok(x.lower<8/12&&x.upper>8/12);
});
test('exact McNemar reports discordant paired outcomes',()=>{
  assert.deepEqual(exactMcNemar([true,true,false,false],[true,false,true,false]),{aOnly:1,bOnly:1,discordant:2,p:1});
  assert.equal(exactMcNemar([true,true],[true,true]).p,1);
});

test('Holm correction controls family-wise error across paired comparisons',()=>{
  assert.deepEqual(holmAdjust([0.01,0.04]),[0.02,0.04]);
  assert.deepEqual(holmAdjust([0.04,0.01,0.03]),[0.06,0.03,0.06]);
});
