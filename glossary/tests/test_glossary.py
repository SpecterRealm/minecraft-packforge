import unittest

import glossary


class Glossary(unittest.TestCase):
    def test_a_to_z_and_defined(self):
        names = [t for t, _, _ in glossary.TERMS]
        self.assertEqual(names, sorted(names, key=str.lower))
        self.assertEqual(len(names), len(set(n.lower() for n in names)))
        for t, full, meaning in glossary.TERMS:
            self.assertTrue(meaning.strip(), t)
            if t.isupper() and len(t) <= 5:           # an acronym says what it stands for
                self.assertTrue(full.strip(), t)

    def test_category_labels_are_defined(self):
        import categories
        for group, labels in categories.ITEM_GROUPS.items():
            self.assertEqual(labels, sorted(labels), group)
            for label in labels:
                self.assertIn(label, categories.DEFINITIONS, label)
