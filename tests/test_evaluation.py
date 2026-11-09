import copy
import json
from pathlib import Path
import unittest

from app.evaluation import evaluate


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).parents[1] / "examples/evaluation.json").read_text())

    def test_counts_include_duplicates_and_false_closures(self):
        result = evaluate(self.data)["overall"]
        self.assertEqual(result["point_precision"], {"numerator": 2, "denominator": 3, "value": 2/3})
        self.assertEqual(result["point_recall"]["value"], 1)
        self.assertEqual(result["response_status_accuracy"]["value"], .5)
        self.assertEqual(result["false_closure_rate"]["value"], 1)
        self.assertEqual(result["agreement_precision"]["value"], 1)

    def test_zero_denominators_are_null(self):
        first = evaluate(self.data)["checkpoints"][0]["metrics"]
        self.assertIsNone(first["agreement_recall"]["value"])
        for snap in self.data["predictions"]:
            snap["points"] = []
            snap["agreements"] = []
        for match in self.data["matches"]:
            match["points"] = []
            match["agreements"] = []
        result = evaluate(self.data)["overall"]
        self.assertEqual(result["point_recall"]["value"], 0)
        self.assertIsNone(result["point_precision"]["value"])
        self.assertIsNone(result["response_status_accuracy"]["value"])

    def test_wrong_response_evidence_counts_even_if_status_correct(self):
        self.data["predictions"][1]["points"][0]["response_evidence_ids"] = ["u2"]
        self.data["matches"][1]["points"][0]["response_link_valid"] = False
        metric = evaluate(self.data)["overall"]["response_link_accuracy"]
        self.assertEqual(metric["value"], .5)

    def test_equivalent_reviewed_links_and_missing_links(self):
        self.data["predictions"][1]["points"][0]["response_evidence_ids"] = ["u3", "u4"]
        self.assertEqual(evaluate(self.data)["overall"]["response_link_accuracy"]["value"], 1)
        self.data["predictions"][1]["points"][0]["response_evidence_ids"] = []
        self.assertEqual(evaluate(self.data)["overall"]["response_link_accuracy"]["value"], .5)

    def test_link_denominator_requires_gold_response(self):
        self.data["gold"][0]["points"][0]["response_evidence_ids"] = []
        self.assertEqual(evaluate(self.data)["overall"]["response_link_accuracy"]["denominator"], 1)

    def test_rejects_invalid_evaluation(self):
        mutations = [
            lambda d: d["predictions"][1]["agreements"][0].update(status="withdrawn"),
            lambda d: d["matches"][0]["points"][0].pop("response_link_valid"),
            lambda d: d["matches"][0].update(reviewed=False),
            lambda d: d["matches"][0]["points"].append({"gold_id":"g1", "prediction_id":"p1"}),
            lambda d: d["matches"][0]["points"][0].update(gold_id="missing"),
            lambda d: d["predictions"][0].update(through_utterance_id="u4"),
            lambda d: d["predictions"][0]["points"][0].update(evidence_ids=["u4"]),
            lambda d: d["predictions"][0]["points"][0].update(response_evidence_ids=["unknown"]),
            lambda d: d["predictions"][0]["points"].append(copy.deepcopy(d["predictions"][0]["points"][0])),
            lambda d: d["predictions"].pop(),
            lambda d: d["predictions"][0]["points"][0].update(status="agreed"),
            lambda d: d["transcript"].append(copy.deepcopy(d["transcript"][0])),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                data = copy.deepcopy(self.data)
                mutate(data)
                with self.assertRaises(ValueError):
                    evaluate(data)

    def add_links(self, data):
        """Jordan's Monday counteroffer contests Alex's Friday request; the agreement settles both."""
        data["predictions"][1]["points"].append({"id": "p3", "description": "Monday delivery", "status": "unaddressed",
                                                 "evidence_ids": ["u3"], "response_evidence_ids": [], "contests": ["p1"]})
        data["predictions"][1]["agreements"][0]["point_ids"] = ["p1", "p3"]
        data["gold"][1]["agreements"][0]["point_ids"] = ["g1"]
        return data

    def test_valid_issue_links_are_accepted(self):
        evaluate(self.add_links(self.data))
        self.data["predictions"][1]["points"][2]["speaker"] = "Jordan"
        evaluate(self.data)

    def test_rejects_invalid_issue_links(self):
        mutations = [
            lambda d: d["predictions"][1]["points"][2].update(contests=["p9"]),
            lambda d: d["predictions"][1]["points"][2].update(contests=["p3"]),
            lambda d: d["predictions"][1]["points"][1].update(contests=["p1"]),
            lambda d: d["predictions"][1]["points"][2].update(speaker="Alex"),
            lambda d: d["predictions"][1]["points"][2].update(evidence_ids=["u3", "u4"]),
            lambda d: d["predictions"][1]["points"][2].update(contests="p1"),
            lambda d: d["predictions"][1]["agreements"][0].update(point_ids=["p1", "p9"]),
            lambda d: d["gold"][1]["agreements"][0].update(point_ids=["p1"]),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                data = self.add_links(copy.deepcopy(self.data))
                mutate(data)
                with self.assertRaises(ValueError):
                    evaluate(data)

    def test_no_automatic_wording_match(self):
        self.data["matches"][0]["points"] = []
        self.assertEqual(evaluate(self.data)["checkpoints"][0]["metrics"]["point_recall"]["value"], 0)


if __name__ == "__main__":
    unittest.main()
