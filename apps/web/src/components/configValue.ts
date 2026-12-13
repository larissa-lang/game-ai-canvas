export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export type ParsedConfigValue =
  | { ok: true; value: unknown }
  | { ok: false; error: string };

export function parseConfigJson(raw: string, template: unknown): ParsedConfigValue {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ok: false, error: '不是合法 JSON' };
  }

  if (Array.isArray(template) && !Array.isArray(parsed)) {
    return { ok: false, error: '需要是 JSON 数组' };
  }
  if (isRecord(template) && !isRecord(parsed)) {
    return { ok: false, error: '需要是 JSON 对象' };
  }
  return { ok: true, value: parsed };
}
