import {test,expect} from "bun:test";
import {spokenSentence} from "../web/speech.js";
test("remove marked theatrical cues, not meaningful emphasis",()=>{
  expect(spokenSentence("*ahem* Bloody hell, sir.")).toBe("Bloody hell, sir.");
  expect(spokenSentence("**snaps fingers** You *really* did that.")).toBe("You really did that.");
  expect(spokenSentence("A *very* useful tool.")).toBe("A very useful tool.");
  expect(spokenSentence("*ahem*")).toBe("");
});
