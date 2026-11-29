from typing import TypedDict
from langgraph.graph import StateGraph, START, END
import re
import time


class QAState(TypedDict, total=False):
    question: str
    scope: str
    document_id: str
    mode: str
    top_k: int
    evidence: list[dict]
    answer: str
    status: str
    events: list[dict]
    model_call: dict
    warning: str


def build_graph(store, model):
    def retrieve(state):
        start = time.perf_counter()
        try:
            if not state.get('document_id') and len(store.repo.list_documents(state['scope'])) > 1:
                return {'status': 'needs_product', 'answer': '资料库中有多款产品，请先在“产品手册”中选择对应产品，再提问。这样可以避免混用不同型号的操作步骤。', 'evidence': [], 'events': [{'node': 'select_product', 'message': '需要明确产品范围'}]}
            evidence = store.search(state['question'], state['scope'], state.get('document_id', ''), state['top_k'])
            return {'evidence': evidence, 'events': [{'node': 'retrieve', 'message': f'检索到 {len(evidence)} 个相关片段', 'ms': round((time.perf_counter() - start) * 1000)}]}
        except Exception as exc:
            return {'status': 'error', 'answer': f'检索失败：{exc}', 'evidence': [], 'events': [{'node': 'retrieve', 'message': '检索失败'}]}

    def route(state):
        if state.get('status') in {'error', 'needs_product'}:
            return END
        return 'answer' if state['evidence'] else 'no_evidence'

    def no_evidence(state):
        return {'status': 'no_evidence', 'answer': '当前资料中没有找到足够相关的内容。请检查产品选择，补充产品型号或上传对应说明书。',
                'events': state['events'] + [{'node': 'no_evidence', 'message': '没有足够依据，不调用模型'}]}

    def answer(state):
        evidence = state['evidence']
        if state['mode'] == 'extractive':
            return {'status': 'extractive', 'answer': '\n\n'.join(f'[{i + 1}] {c["text"]}' for i, c in enumerate(evidence)),
                    'events': state['events'] + [{'node': 'answer', 'message': '仅展示检索原文，未调用生成模型'}], 'model_call': {}}
        try:
            text, call = model.generate(state['question'], evidence)
            if text.strip().rstrip('。.!！') == '手册未说明':
                return {'status': 'no_evidence', 'answer': '手册未说明。检索片段未提供该问题的答案，请核对产品型号或补充资料。',
                        'model_call': call, 'events': state['events'] + [{'node': 'answer', 'message': '模型判断当前片段未提供答案', 'ms': call['generation_ms']}]}
            # A small deterministic guard catches invented numbers and truncation.
            # It is not a semantic proof; source text remains visible for checking.
            reference = '\n'.join(c['text'] for c in evidence)
            unsupported_numbers = [n for n in re.findall(r'\d+(?:\.\d+)?', re.sub(r'^\s*\d+[.、)]\s*', '', text, flags=re.M)) if n not in reference]
            normalized = re.sub(r'\W+', '', text.lower())
            source = re.sub(r'\W+', '', reference.lower())
            grams = {normalized[i:i+2] for i in range(len(normalized)-1)}
            coverage = sum(g in source for g in grams) / max(len(grams), 1)
            call['evidence_bigram_coverage'] = round(coverage, 3)
            warning = '模型整理内容需结合下方原文核对。'
            status = 'answered'
            if unsupported_numbers or call.get('truncated') or coverage < 0.65:
                call['draft'] = text
                text = '\n\n'.join(f'[{i + 1}] {c["text"]}' for i, c in enumerate(evidence))
                warning = '模型输出未通过依据检查（数字、文本重合或完整性），已改为显示检索原文。'
                status = 'grounded_fallback'
            return {'status': status, 'answer': text, 'warning': warning, 'model_call': call,
                    'events': state['events'] + [{'node': 'answer', 'message': '完成本地模型推理', 'ms': call['generation_ms']}, {'node': 'sources', 'message': '按检索片段返回来源和图片'}]}
        except Exception as exc:
            return {'status': 'error', 'answer': f'模型调用失败：{exc}', 'events': state['events'] + [{'node': 'answer', 'message': '模型调用失败'}]}

    graph = StateGraph(QAState)
    graph.add_node('retrieve', retrieve)
    graph.add_node('no_evidence', no_evidence)
    graph.add_node('answer', answer)
    graph.add_edge(START, 'retrieve')
    graph.add_conditional_edges('retrieve', route)
    graph.add_edge('no_evidence', END)
    graph.add_edge('answer', END)
    return graph.compile()
