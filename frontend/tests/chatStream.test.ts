import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readChatStream } from '../src/chatStream'

const final = (response: string) => ({ type: 'done', response, speech_text: response, sources: [], status: 'success', ttft: 0.2, response_time: 1 })
const events = (...values: object[]) => values.map(value => JSON.stringify(value) + '\n').join('')
function response(text: string, step = 1) {
  const bytes = new TextEncoder().encode(text)
  let offset = 0
  return new Response(new ReadableStream<Uint8Array>({ pull(controller) {
    if (offset >= bytes.length) { controller.close(); return }
    controller.enqueue(bytes.slice(offset, offset + step)); offset += step
  } }), { headers: { 'content-type': 'application/x-ndjson' } })
}
function callbacks() {
  const seen: string[] = []
  return { seen, handlers: { delta: (text: string) => seen.push(text), reset: () => seen.push('RESET'), tool: (name: string) => seen.push(name), working: () => seen.push('WORK') } }
}
test('handles arbitrary UTF-8 and JSON boundaries', async () => {
  const { seen, handlers } = callbacks()
  const result = await readChatStream(response(events({type:'delta',text:'Été '},{type:'heartbeat'},{type:'delta',text:'🌍'},final('Été 🌍'))),handlers)
  assert.equal(result.response,'Été 🌍'); assert.deepEqual(seen,['Été ','🌍'])
})
test('reset discards provisional text and tool status stays separate', async () => {
  const { seen, handlers } = callbacks()
  const result = await readChatStream(response(events({type:'delta',text:'old'},{type:'reset'},{type:'tool',name:'calculate'},{type:'working'},{type:'delta',text:'4'},final('4')),4096),handlers)
  assert.equal(result.response,'4'); assert.deepEqual(seen,['old','RESET','calculate','WORK','4'])
})
test('truncated response cannot be committed', async () => {
  await assert.rejects(readChatStream(response(events({type:'delta',text:'partial'})),callbacks().handlers),/complete response/)
})
test('server error is surfaced', async () => {
  await assert.rejects(readChatStream(response(events({type:'error',message:'failed'})),callbacks().handlers),/failed/)
})
test('inconsistent final response is rejected', async () => {
  await assert.rejects(readChatStream(response(events({type:'delta',text:'x'},final('different'))),callbacks().handlers),/Invalid final/)
})
test('HTTP and unexpected content types are rejected', async () => {
  await assert.rejects(readChatStream(new Response('{"detail":"blocked"}',{status:403}),callbacks().handlers),/blocked/)
  await assert.rejects(readChatStream(new Response('html'),callbacks().handlers),/Invalid stream/)
})
test('read failure propagates without a final result', async () => {
  const body = new ReadableStream<Uint8Array>({ start(controller) { controller.error(new Error('aborted')) } })
  await assert.rejects(readChatStream(new Response(body,{headers:{'content-type':'application/x-ndjson'}}),callbacks().handlers),/aborted/)
})
