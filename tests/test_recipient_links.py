from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from recipient_links import matches


class CrossToolMatches(unittest.TestCase):
    def test_only_exact_name_or_alias_not_keywords_and_placeholders(self):
        projects = [{'partner': n} for n in ['Uncoded', '', 'Université Laval', 'McGill', 'CARE Canada']]
        records = [{'recipient': 'UNIVERSITE LAVAL', 'alias': 'MCGILL'},
                   {'recipient': 'HEALTH CARE CANADA'}, {'recipient': 'Uncoded'}]
        self.assertEqual(matches(projects, records), ['McGill', 'Université Laval'])
