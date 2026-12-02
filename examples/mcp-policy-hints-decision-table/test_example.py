"""Expected outcomes for this example. Author: Sandeep Belgavi."""
import json
import unittest

import example as ex


class PolicyHints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = ex.main()

    def test_matches_recorded_output(self):
        with open('expected.json', encoding='utf-8') as f:
            self.assertEqual(json.loads(json.dumps(self.r)), json.load(f))

    def test_omitted_tool_disabled_means_enabled_and_is_reported(self):
        row = self.r['table_v1']['inventory_adjust']
        self.assertTrue(row['enabled'])
        self.assertEqual(row['defaulted'], ['toolDisabled', 'hitlMode'])

    def test_unknown_mode_fails_closed(self):
        row = self.r['table_v1']['gift_cards_issue']
        self.assertEqual((row['enabled'], row['approval']), (False, 'deny'))

    def test_conditional_mode_without_a_local_rule_becomes_always(self):
        self.assertEqual(self.r['table_v1']['loyalty_adjust']['approval'], 'always')

    def test_conditional_mode_uses_the_local_rule(self):
        d = {(x['tool'], json.dumps(x['args'], sort_keys=True)): x['decision'] for x in self.r['decisions_v1']}
        self.assertEqual(d[('refunds_issue', json.dumps({'amount': 24.0, 'currency': 'INR'}, sort_keys=True))], 'allow')
        self.assertEqual(d[('refunds_issue', json.dumps({'amount': 180.0, 'currency': 'INR'}, sort_keys=True))], 'ask a person')

    def test_diff_flags_every_loosened_rule_and_new_tool(self):
        flagged = [(c['tool'], c['change']) for c in self.r['diff_v1_to_v2'] if c['review']]
        self.assertEqual(flagged, [('customers_delete', 'looser'), ('orders_cancel', 'looser'), ('suppliers_pay', 'new tool')])

    def test_removing_tool_disabled_silently_enables_a_tool(self):
        before = [x['decision'] for x in self.r['decisions_v1'] if x['tool'] == 'orders_cancel']
        after = [x['decision'] for x in self.r['decisions_v2'] if x['tool'] == 'orders_cancel']
        self.assertEqual((before, after), (['deny'], ['ask a person']))

    def test_non_boolean_tool_disabled_fails_closed(self):
        row = ex.compile_tool({'name': 'x', '_meta': {ex.NAMESPACE: {'authorization': {'toolDisabled': 'false'}}}})
        self.assertEqual((row['enabled'], row['approval']), (False, 'deny'))

    def test_read_only_tool_is_not_flagged_as_destructive(self):
        self.assertFalse(any('destructive' in f for f in self.r['table_v1']['orders_get']['findings']))


if __name__ == '__main__':
    unittest.main()
