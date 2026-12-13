# Game AI Canvas
以 docs/SPEC.md 为唯一需求来源。
规则：
- 先给计划，等我确认后再改代码；小步提交，每一步都可运行。
- 后端 Python 3.11+ / FastAPI，前端 React + TypeScript + Vite，前端禁止使用 any。
- 执行引擎、校验规则、ops 应用必须有单元测试。
- 不引入 SPEC 之外的大依赖；确有需要先说明理由。
- 所有 LLM 调用统一走 llm 客户端，支持 mock / replay / live 三种模式。
- 不编造功能：未实现的内容写进 README 的 Known Limitations。