import unittest
from jarvis import brevity

class BrevityTests(unittest.TestCase):
    def test_targets_and_banter(self):
        for level,target in enumerate(("5–15","15–35","50–150")):
            text=brevity.instruction(level)
            self.assertIn(target,text)
            self.assertIn("one sharp comeback and stop",text)
            self.assertIn("Never explain your own jokes",text)
            self.assertIn("targets, not hard limits",text)

    def test_safety_and_detail_override(self):
        for level in range(3):
            text=brevity.instruction(level)
            self.assertIn("safety and accuracy override brevity",text)
            self.assertIn("explicit requests",text)
            self.assertIn("actionable guidance first",text)
        self.assertIn("one line of 5–15 words",brevity.instruction(2,boot=True))

    def test_baseline_and_budget(self):
        self.assertEqual([brevity.instruction(i,style="baseline") for i in range(3)],
                         ["One brief sentence.","Concise spoken answer.","Moderately detailed spoken answer."])
        self.assertEqual([brevity.budget(i,False) for i in range(3)],[240,240,480])
        self.assertEqual([brevity.budget(i,False,style="baseline") for i in range(3)],[96,240,480])
        self.assertEqual([brevity.budget(i,True) for i in range(3)],[512,768,1024])

    def test_invalid_and_word_count(self):
        for invalid in (True,-1,3,"1",None):
            with self.assertRaises(ValueError):
                brevity.instruction(invalid)
        with self.assertRaises(ValueError):
            brevity.instruction(1,style="unknown")
        with self.assertRaises(ValueError):
            brevity.budget(1,1)
        self.assertEqual(brevity.word_count("  Hello, sir.\nNow stop. "),4)
        self.assertEqual(brevity.word_count(""),0)

if __name__=="__main__":
    unittest.main()
