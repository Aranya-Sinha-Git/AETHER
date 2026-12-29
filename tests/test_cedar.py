import asyncio
import unittest

from aether.cedar import RULES, answers, passage, validate
from aether.providers.fixture import FixtureProvider, IncompleteResponse


class CedarTest(unittest.TestCase):
    def test_data_and_versioned_answers(self):
        validate()
        self.assertGreaterEqual(len(RULES), 20)
        self.assertNotEqual(answers('v1', 'gpu_student'), answers('v1', 'gpu_staff'))
        self.assertNotEqual(answers('v1', 'gpu_student'), answers('v2', 'gpu_student'))
        self.assertEqual({r['split'] for r in RULES}, {'development', 'held_out'})
        self.assertEqual(answers('v1', 'gpu_student'), '2 hours')
        self.assertEqual(answers('v1', 'gpu_staff'), '6 hours')
        self.assertEqual(answers('v2', 'gpu_student'), '3 hours')
        for rule in RULES:
            for version in ('v1', 'v2'):
                self.assertIn(answers(version, rule['id']), passage(version, rule))
                self.assertIn(answers(version, rule['id'], 'exception'), passage(version, rule))
                self.assertEqual(rule['passage_ids'][version], version + '.' + rule['id'])
                self.assertTrue(answers(version, rule['id'], 'near_miss').startswith('No;'))

    def test_provider_modes(self):
        async def run():
            p = FixtureProvider()
            first = await p.complete('v1', 'gpu_student')
            second = await p.complete('v1', 'gpu_student')
            self.assertEqual(first, second)
            self.assertTrue(first['synthetic'])
            self.assertEqual(p.calls, 2)
            with self.assertRaises(IncompleteResponse):
                await FixtureProvider(incomplete=True).complete('v1', 'gpu_student')
            with self.assertRaises(TimeoutError):
                await FixtureProvider(delay=0.05).complete('v1', 'gpu_student', timeout=0.001)
            delayed = await FixtureProvider(delay=0.001).complete('v1', 'gpu_student', timeout=1)
            self.assertEqual(first, delayed)
        asyncio.run(run())


if __name__ == '__main__':
    unittest.main()

