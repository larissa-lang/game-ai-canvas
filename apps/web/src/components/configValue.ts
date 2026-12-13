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

export function parseConfigJsonDraft(
  raw: string | undefined,
  template: unknown,
): ParsedConfigValue | null {
  // 用户没有编辑该 JSON 字段时不提交，避免把默认值写回当前配置。
  if (raw === undefined) return null;
  return parseConfigJson(raw, template);
}
