"""Compile MCP tool policy hints from a registry snapshot into an explicit per-tool decision table. Author: Sandeep Belgavi.

Google's Agent Registry release note of 19 November 2026 announced (Preview) MCP tool metadata that carries
Identity-Aware Proxy policy hints for tool enablement and human-in-the-loop approval under the _meta namespace
com.googleapis.iap/PolicyHints. Per the documentation, an omitted toolDisabled means the tool is enabled, and the
approval mode distinguishes no approval, approval always, and approval only when the call is judged unsafe.

This example does not call Google Cloud. It reads two synthetic registry snapshots for a Belgavi's Book Store help
desk, and for every tool decides explicitly: enabled or not, which approval rule applies, and which local
definition of "unsafe" a conditional mode uses. It fails closed on anything it cannot interpret, reports every
value that was defaulted rather than written, and diffs two snapshots so a loosened rule is reviewed before rollout.

Run: python example.py            (prints JSON; compare with expected.json)
"""
import json

NAMESPACE = 'com.googleapis.iap/PolicyHints'
# Mode strings as written on the Agent Registry MCP schema page read on 1 December 2026 (that page shows
# "Last updated 2026-12-01"). Check them against the current page before relying on this mapping.
MODE_NAMES = {'HITL_MODE_DISABLED': 'never', 'HITL_MODE_ALWAYS': 'always', 'HITL_MODE_IF_UNSAFE': 'when_unsafe',
              'HITL_MODE_UNSPECIFIED': 'unspecified'}
# Local, reviewed definitions of "unsafe" for tools whose mode asks for approval only when unsafe.
UNSAFE_RULES = {
    'refunds_issue': {'id': 'refund-over-50', 'test': lambda a: float(a.get('amount', 0)) > 50 or a.get('currency', 'INR') != 'INR'},
    'customers_email': {'id': 'external-recipient', 'test': lambda a: not str(a.get('to', '')).endswith('@belgavi-books.example')},
}
UNSPECIFIED_POLICY = 'always'   # what this deployment does when the mode is missing or unspecified


def tool(name, read_only=None, destructive=None, disabled=None, mode=None):
    ann = {k: v for k, v in (('readOnlyHint', read_only), ('destructiveHint', destructive)) if v is not None}
    auth = {k: v for k, v in (('toolDisabled', disabled), ('hitlMode', mode)) if v is not None}
    t = {'name': name, 'annotations': ann}
    if auth:
        t['_meta'] = {NAMESPACE: {'authorization': auth}}
    return t


SNAPSHOT_V1 = [
    tool('orders_get', read_only=True, mode='HITL_MODE_DISABLED'),
    tool('cases_note', read_only=False, destructive=False, mode='HITL_MODE_DISABLED'),
    tool('refunds_issue', destructive=True, mode='HITL_MODE_IF_UNSAFE'),
    tool('customers_email', destructive=False, mode='HITL_MODE_IF_UNSAFE'),
    tool('orders_cancel', destructive=True, disabled=True),
    tool('customers_delete', destructive=True, mode='HITL_MODE_ALWAYS'),
    tool('inventory_adjust', destructive=True),
    tool('gift_cards_issue', destructive=True, mode='HITL_MODE_SOMETIMES'),
    tool('loyalty_adjust', destructive=True, mode='HITL_MODE_IF_UNSAFE'),
]
# A later snapshot: one hint removed, one loosened, one new tool without hints.
SNAPSHOT_V2 = [t for t in SNAPSHOT_V1 if t['name'] not in ('orders_cancel', 'customers_delete')] + [
    tool('orders_cancel', destructive=True),
    tool('customers_delete', destructive=True, mode='HITL_MODE_DISABLED'),
    tool('suppliers_pay', destructive=True),
]


def compile_tool(t):
    auth = t.get('_meta', {}).get(NAMESPACE, {}).get('authorization', {})
    findings = []
    if 'toolDisabled' in auth:
        if not isinstance(auth['toolDisabled'], bool):
            return {'tool': t['name'], 'enabled': False, 'approval': 'deny', 'unsafe_rule': None, 'defaulted': [],
                    'findings': ['toolDisabled is not a boolean: fail closed']}
        enabled = not auth['toolDisabled']
        defaulted = []
    else:
        enabled, defaulted = True, ['toolDisabled']
        findings.append('toolDisabled omitted: enabled by the documented default; write it explicitly')
    raw = auth.get('hitlMode')
    if raw is None:
        defaulted.append('hitlMode')
        mode = 'unspecified'
    elif raw in MODE_NAMES:
        mode = MODE_NAMES[raw]
    else:
        return {'tool': t['name'], 'enabled': False, 'approval': 'deny', 'unsafe_rule': None, 'defaulted': defaulted,
                'findings': findings + [f'unknown hitlMode {raw!r}: fail closed (deny)']}
    rule = None
    if mode == 'unspecified':
        approval = UNSPECIFIED_POLICY
        findings.append(f'approval mode missing or unspecified: local policy applies ({UNSPECIFIED_POLICY})')
    elif mode == 'when_unsafe':
        if t['name'] in UNSAFE_RULES:
            approval, rule = 'when_unsafe', UNSAFE_RULES[t['name']]['id']
        else:
            approval = 'always'
            findings.append('approval only when unsafe, but no local definition of unsafe: approval always')
    else:
        approval = mode
    ann = t.get('annotations', {})
    destructive = not ann.get('readOnlyHint', False) and ann.get('destructiveHint', True)
    if enabled and approval == 'never' and destructive:
        findings.append('destructive (annotation or its default) with no approval: needs an owner sign-off')
    return {'tool': t['name'], 'enabled': enabled, 'approval': approval if enabled else 'n/a', 'unsafe_rule': rule,
            'defaulted': defaulted, 'findings': findings}


def compile_snapshot(snapshot):
    return {row['tool']: row for row in (compile_tool(t) for t in sorted(snapshot, key=lambda t: t['name']))}


STRICTNESS = {'deny': 4, 'n/a': 4, 'always': 3, 'when_unsafe': 2, 'never': 1}


def diff(old, new):
    changes = []
    for name in sorted(set(old) | set(new)):
        a, b = old.get(name), new.get(name)
        if a is None:
            changes.append({'tool': name, 'change': 'new tool', 'now': [b['enabled'], b['approval']], 'review': True})
            continue
        if b is None:
            changes.append({'tool': name, 'change': 'removed', 'review': False})
            continue
        if (a['enabled'], a['approval']) == (b['enabled'], b['approval']):
            continue
        looser = (b['enabled'] and not a['enabled']) or STRICTNESS[b['approval']] < STRICTNESS[a['approval']]
        changes.append({'tool': name, 'change': 'looser' if looser else 'stricter', 'was': [a['enabled'], a['approval']],
                        'now': [b['enabled'], b['approval']], 'review': looser})
    return changes


def decide(table, name, args):
    row = table.get(name)
    if row is None or not row['enabled'] or row['approval'] == 'deny':
        return 'deny'
    if row['approval'] == 'always':
        return 'ask a person'
    if row['approval'] == 'when_unsafe':
        return 'ask a person' if UNSAFE_RULES[name]['test'](args) else 'allow'
    return 'allow'


CALLS = [('refunds_issue', {'amount': 24.0, 'currency': 'INR'}), ('refunds_issue', {'amount': 180.0, 'currency': 'INR'}),
         ('customers_email', {'to': 'geetha@belgavi-books.example'}), ('customers_email', {'to': 'someone@elsewhere.example'}),
         ('gift_cards_issue', {'value': 500}), ('orders_cancel', {'order_id': 'BB-4102'}), ('loyalty_adjust', {'points': 200}),
         ('inventory_adjust', {'isbn': '978-0-00-100014-2', 'delta': -1}), ('orders_get', {'order_id': 'BB-4102'})]


def main():
    v1, v2 = compile_snapshot(SNAPSHOT_V1), compile_snapshot(SNAPSHOT_V2)
    return {'table_v1': v1, 'decisions_v1': [{'tool': n, 'args': a, 'decision': decide(v1, n, a)} for n, a in CALLS],
            'diff_v1_to_v2': diff(v1, v2),
            'decisions_v2': [{'tool': n, 'args': a, 'decision': decide(v2, n, a)} for n, a in CALLS]}


if __name__ == '__main__':
    print(json.dumps(main(), indent=2))
