"""Opt-in integration with a tiny, random Qwen3. No pretrained weights or network."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from jarvis import charm_train as train


@unittest.skipUnless(os.environ.get("JARVIS_TEST_CHARM_ML") == "1", "needs LAB-009 training environment")
class TinyQwen(unittest.TestCase):
    def test_adapter_updates_reference_and_reloading(self):
        import torch
        from peft import prepare_model_for_kbit_training
        from transformers import AutoModelForCausalLM, BitsAndBytesConfig, Qwen3Config, Qwen3ForCausalLM
        root = Path(self.enterContext(TemporaryDirectory()))
        torch.set_num_threads(2)
        torch.manual_seed(81)
        config = Qwen3Config(vocab_size=512, hidden_size=128, head_dim=64, intermediate_size=256,
                             num_hidden_layers=1, num_attention_heads=2, num_key_value_heads=1,
                             eos_token_id=2, pad_token_id=0)
        Qwen3ForCausalLM(config).save_pretrained(root/"tiny")
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                  bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)

        def tiny():
            model = AutoModelForCausalLM.from_pretrained(
                root/"tiny", quantization_config=quant, device_map={"": "cpu"},
                dtype=torch.bfloat16, local_files_only=True, use_safetensors=True)
            self.assertTrue(model.is_loaded_in_4bit)
            return prepare_model_for_kbit_training(model, use_gradient_checkpointing=False)

        a, b = ([1, 3, 4], [5, 6, 2]), ([1, 3, 4], [9, 10, 2])
        model = train.attach(tiny())
        frozen = {k: p.detach().clone() for k, p in model.named_parameters() if not p.requires_grad}
        logits = model(input_ids=torch.tensor([[1, 3, 4, 5, 6]])).logits.log_softmax(-1)
        expected = sum(logits[0, i+2, token] for i, token in enumerate(a[1]))
        torch.testing.assert_close(train.logp(model, a), expected)
        log = train.fit(model, [a]*5, False, 1, root/"sft")
        self.assertEqual(len(log["losses"]), 2)
        self.assertGreater(log["max_update"], 0)
        for name, p in model.named_parameters():
            if name in frozen:
                self.assertTrue(torch.equal(p, frozen[name]))
        policy = train.attach(tiny(), root/"sft")
        with torch.no_grad():
            margin = float(train.logp(policy, a)-train.logp(policy, b))
        dpo = train.fit(policy, [(a, b)], True, 2, root/"dpo")
        self.assertAlmostEqual(dpo["reference_margins"][0], margin, places=5)
        self.assertGreater(dpo["max_update"], 0)
        self.assertLess(dpo["losses"][1], dpo["losses"][0])
        exam = train.attach(tiny(), root/"sft", train=False)
        exam.load_adapter(str(root/"dpo"), adapter_name="dpo", is_trainable=False, local_files_only=True)
        exam.set_adapter("dpo")
        exam.eval()
        with torch.no_grad():
            self.assertGreater(float(train.logp(exam, a)-train.logp(exam, b)), margin)
