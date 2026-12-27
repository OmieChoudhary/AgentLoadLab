import { test } from 'node:test'
import assert from 'node:assert/strict'
import { curve, fmt, parseGrid, scenarioKey, setOverride, type Forecast, type Point, type Scenario } from '../src/model.ts'

test('the grid keeps explicit discrete points and rejects duplicates and invalid values', () => {
  assert.deepEqual(parseGrid('32, 2, 8'), [2,8,32])
  for (const bad of ['1,1','0,8','2,33','1,2,3,4,5,6,7,8,9','a','']) assert.throws(() => parseGrid(bad))
})
test('missing metrics remain blank while zero is reported', () => {
  assert.equal(fmt(null), '—')
  assert.equal(fmt(0), '0.0')
  assert.equal(fmt(100.283, 2), '100.28')
})
test('scenarios replace one override and preserve the previous input', () => {
  const spec: Scenario = {topology:'invoice-erp', method:'B3', grid:[2,8],size:25,p95_limit_ms:180,overrides:[]}
  const one = setOverride(spec,{target:'erp',kind:'workers',value:2})
  const two = setOverride(one,{target:'erp',kind:'workers',value:3})
  assert.deepEqual(spec.overrides,[])
  assert.deepEqual(two.overrides,[{target:'erp',kind:'workers',value:3}])
})
test('chart transforms preserve unsupported points and keep bounds separate', () => {
  const settings: Scenario = {topology:'invoice-erp',method:'B1',grid:[2,8],size:25,p95_limit_ms:180,overrides:[]}
  const p = {n:2,throughput:null,bound:100,mean:null,p95:null} as Point
  const q = {...p,n:8,bound:null}
  const run = {settings,baseline:[p,q],scenario:[p,q]} as Forecast
  assert.deepEqual(curve(run,'throughput'),[{n:2,baseline:100,variant:100},{n:8,baseline:null,variant:null}])
  assert.equal(curve(run,'p95')[0].baseline,null)
})

test('serialized Python metadata and ordering do not mark a completed scenario as pending', () => {
  const draft = {topology:'invoice-erp', method:'B3', grid:[2,8],size:25,p95_limit_ms:180,overrides:[{kind:'workers',target:'erp',value:2}]} as Scenario
  const server = {...draft, overrides:[{schema_version:'1.0',target:'erp',kind:'workers',value:2}]}
  assert.equal(scenarioKey(draft), scenarioKey(server))
})
