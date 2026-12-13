import { describe, expect, it } from 'vitest';
import { parseConfigJson, parseConfigJsonDraft } from './configValue';

describe('parseConfigJson', () => {
  it('accepts a JSON object for an object template', () => {
    expect(parseConfigJson('{"max":1}', { max: 0 })).toEqual({
      ok: true,
      value: { max: 1 },
    });
  });

  it('accepts a JSON array for an array template', () => {
    expect(parseConfigJson('["a"]', [])).toEqual({ ok: true, value: ['a'] });
  });

  it('rejects an array for an object template', () => {
    const result = parseConfigJson('[]', { max: 0 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('对象');
  });

  it('rejects an object for an array template', () => {
    const result = parseConfigJson('{}', []);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('数组');
  });

  it('rejects invalid JSON', () => {
    const result = parseConfigJson('{', { max: 0 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.error).toContain('JSON');
  });

  it('returns null when a json field was not edited', () => {
    expect(parseConfigJsonDraft(undefined, { max: 0 })).toBeNull();
  });

  it('parses an edited json draft', () => {
    expect(parseConfigJsonDraft('{"max":2}', { max: 0 })).toEqual({
      ok: true,
      value: { max: 2 },
    });
  });
});
