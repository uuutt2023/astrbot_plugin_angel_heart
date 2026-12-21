#!/usr/bin/env python3
import asyncio, ast, io, os, subprocess, sys, tokenize

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fakes import FakeEvent, FakeMemoryService, FakeEmotionProvider  # noqa: E402
from _common import repo_roots as _repo_roots, add_to_path as _add_to_path  # noqa: E402

_add_to_path(_repo_roots())

from astrbot_plugin_angel_heart.core.collab import decision_context as ah_ctx  # noqa: E402
from astrbot_plugin_livingmemory.collab import memory_collab as CONTRACT  # noqa: E402

AH_ROOT = _repo_roots()['astrbot_plugin_angel_heart']

#: 判定逻辑函数：这些函数定义了「概率怎么变成要不要接话」，改动即语义漂移
DECISION_LOGIC_FUNCS = (
    'decide_should_reply',   # 概率 → 接话与否（抽样 / 阈值两种口径）
    'build_decision',        # 概率 + 选项 → SecretaryDecision（正向条件规则）
    'build_questions',       # 四道判定题（题面与选项）
    'build_state',           # 交给决策模型的上下文
    '_map_answers',          # 答案 → 概率与回复策略
    'guess_topic',           # 话题近似
)


def _root_with_decider():
    """取「含 core/jev_decider.py 的根提交」作为基准。

    合流之后主干有多个根提交（上游那条线的根里没有这个文件），
    按位置取最后一个会取错基准，必须按「文件是否存在」来选。
    """
    roots = subprocess.run(
        ['git', '-C', AH_ROOT, 'rev-list', '--max-parents=0', 'HEAD'],
        capture_output=True, text=True,
    ).stdout.split()
    for rev in roots:
        exists = subprocess.run(
            ['git', '-C', AH_ROOT, 'cat-file', '-e', '%s:core/jev_decider.py' % rev],
            capture_output=True,
        )
        if exists.returncode == 0:
            return rev
    return ''


def _git_show(rev, path):
    out = subprocess.run(
        ['git', '-C', AH_ROOT, 'show', '%s:%s' % (rev, path)],
        capture_output=True, text=True,
    )
    return out.stdout if out.returncode == 0 else ''


def _func_source(source, name):
    """取某个函数的源码（按 AST 定位，周围的改动不影响比对）。"""
    if not source.strip():
        return ''
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ''
    lines = source.splitlines(keepends=True)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ''.join(lines[node.lineno - 1:node.end_lineno])
    return ''


def _code_only(source):
    """剥掉注释与文档字符串，只留下真正会被执行的代码。

    迁移说明写在 docstring 里是允许的（例如「不再依赖 astrbot_plugin_jev_gateway」），
    真正要禁掉的是 import 网关模块、读 proxy_url 这类**代码形态**。
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    doc_lines = set()
    for node in ast.walk(tree):
        body = getattr(node, 'body', None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if (isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            doc_lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        tokens = []
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            doc_lines.add(tok.start[0])
    keep = []
    for idx, line in enumerate(source.splitlines(), 1):
        if idx not in doc_lines:
            keep.append(line)
    return '\n'.join(keep)


CONVERSATIONS = []
CONVERSATIONS.append([{'role': 'user', 'content': '今天好累啊'}])
CONVERSATIONS.append([{'role': 'user', 'content': '你还记得我上次说的那个项目吗'}])
CONVERSATIONS.append([{'role': 'user', 'content': '哈哈哈'}])
CONVERSATIONS.append([{'role': 'user', 'content': '帮我看看这个报错'}])
CONVERSATIONS.append([{'role': 'user', 'content': '晚安'}])

FAVS = ['深色模式', '手冲咖啡', '周末爬山', '安静的环境', '粤语']


async def main():
    fails = []
    CONTRACT.get_collab().reset()
    provider = ah_ctx.DecisionContextProvider(config_manager=None)

    # ---------- 1) 无协作上下文：提示词逐字不变 ----------
    empty_ctx = await provider.collect(event=FakeEvent(), query='测试')
    print('  [无上下文] collect() ->', repr(empty_ctx))
    if empty_ctx != '':
        fails.append('没有记忆/情感服务时 collect() 应返回空串，实际 %r' % empty_ctx)
    if ah_ctx.build_decision_context('', '') != '':
        fails.append('两段摘要都为空时 build_decision_context() 应返回空串')

    src = open(os.path.join(AH_ROOT, 'core/llm_analyzer.py'), encoding='utf-8').read()
    if 'if context_text:' not in src:
        fails.append('分析器缺少空摘要保护，提示词可能被改动')
    else:
        print('  [空摘要保护] 分析器以 if context_text: 守卫，提示词逐字不变 OK')

    # ---------- 2) 有协作上下文：结构化且有上限 ----------
    CONTRACT.get_collab().reset()
    frags = []
    for i in range(5):
        frags.append(CONTRACT.MemoryFragment(
            id='m%d' % i, content='用户偏好 %d：喜欢 %s' % (i, FAVS[i])))
    svc = FakeMemoryService(frags)
    CONTRACT.get_collab().register_memory_service(svc)
    CONTRACT.get_collab().register_emotion_provider(FakeEmotionProvider())

    lengths = []
    for conv in CONVERSATIONS:
        ev = FakeEvent()
        digest = await provider.collect(event=ev, query=ah_ctx.build_query(conv))
        lengths.append(len(digest))
        if len(digest) > 600:
            fails.append('决策摘要超上限: %d > 600' % len(digest))
        if '<memories>' in digest or '</memories>' in digest:
            fails.append('决策摘要混入记忆原文标记，会造成二次注入')
        if digest and ('可用记忆' not in digest):
            fails.append('决策摘要不是结构化文本: %r' % digest[:60])
    print('  [有上下文] 五组对话摘要长度 =', lengths, '| 上限 600')
    if max(lengths) == 0:
        fails.append('有记忆服务时摘要仍为空，协作链路未生效')

    # ---------- 3) Jev 判定逻辑未被改动 ----------
    # 合入原生 Decision Provider 后，core/jev_decider.py 的**传输层胶水**必然变化
    # （网关地址门控、幂等键、重试口径），但**判定逻辑**（概率→布尔、阈值、抽样、
    # 策略映射、题面与上下文构造）必须逐字未动。
    # 所以这里比对判定逻辑函数的源码，而不是整个文件——整个文件已经不能当基准了。
    base = _root_with_decider()
    base_src = _git_show(base, 'core/jev_decider.py')
    cur_src = open(os.path.join(AH_ROOT, 'core/jev_decider.py'), encoding='utf-8').read()
    drifted = [
        name for name in DECISION_LOGIC_FUNCS
        if _func_source(base_src, name) != _func_source(cur_src, name)
    ]
    if drifted:
        fails.append('core/jev_decider.py 的判定逻辑被改动: %s' % ', '.join(drifted))
    else:
        print('  [判定逻辑] core/jev_decider.py 的判定逻辑函数逐字未动 OK'
              '（传输层随 Decision Provider 迁移变化属预期）')

    # ---------- 4) 决策调用路径统一为宿主判断层 ----------
    # 判据只看**代码形态**：import 网关模块 / 读 proxy_url 这类残留。
    # 文档与注释里说明「已不再依赖网关」是允许的，不算残留。
    transport_src = open(os.path.join(AH_ROOT, 'core/jev_transport.py'), encoding='utf-8').read()
    transport_code = _code_only(transport_src)
    used_native = ('context.decision' in transport_code) or ('"decision"' in transport_code)
    if not used_native:
        fails.append('core/jev_transport.py 没有走宿主判断层（context.decision）')
    residue = [kw for kw in ('astrbot_plugin_jev_gateway', 'proxy_url', 'proxy_protocol')
               if kw in transport_code]
    if residue:
        fails.append('core/jev_transport.py 仍有旧网关痕迹: %s' % ', '.join(residue))

    # 全仓扫描：插件代码（core/ roles/ collab/ main.py）不得残留网关调用形态
    gateway_residue = []
    for rel in ('core', 'roles', 'collab'):
        base = os.path.join(AH_ROOT, rel)
        for dirpath, _dirs, files in os.walk(base):
            for fn in files:
                if not fn.endswith('.py'):
                    continue
                path = os.path.join(dirpath, fn)
                code = _code_only(open(path, encoding='utf-8').read())
                for kw in ('astrbot_plugin_jev_gateway', 'proxy_url', 'proxy_protocol'):
                    if kw in code:
                        gateway_residue.append('%s: %s' % (os.path.relpath(path, AH_ROOT), kw))
    if gateway_residue:
        fails.append('插件代码仍残留旧网关调用: %s' % ', '.join(sorted(set(gateway_residue))))

    if used_native and not residue and not gateway_residue:
        print('  [传输层] Jev 请求走 context.decision，无旧网关残留 OK')

    if fails:
        print('FAIL:')
        for f in fails:
            print('  -', f)
        return 1
    print('PASS: 决策输入不偏移 / 摘要结构化有上限 / 判定逻辑未动')
    return 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
