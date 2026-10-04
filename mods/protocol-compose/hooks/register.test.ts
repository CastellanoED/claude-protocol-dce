import { test, expect } from 'claude-code/testing'
import { PROTOCOL } from './register'

test('appends the protocol as the last session section', async ($, on) => {
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'base', scope: 'shared' }] }))
  const { sections } = await $.prompt.compose({ model: 'm', promptModel: 'm', surfaces: [], tools: [], traits: [], outputStyle: null } as never)
  expect(sections.length).toBe(2)
  expect(sections[1]).toEqual({ id: 'protocol-compose:protocol', text: PROTOCOL, scope: 'session' })
})
