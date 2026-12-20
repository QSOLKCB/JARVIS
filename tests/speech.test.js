import {test,expect} from "bun:test";import {takeSentences,parseFrame} from "../web/speech.js";test("incremental sentence boundary",()=>{expect(takeSentences("Hello, sir. Next")).toEqual({parts:["Hello, sir."],rest:"Next"});expect(takeSentences("Next!",true)).toEqual({parts:["Next!"],rest:""});});test("reject unknown frames",()=>{expect(()=>parseFrame('{"type":"thinking"}')).toThrow();});test("do not emit incomplete token",()=>{expect(takeSentences("This is incom")).toEqual({parts:[],rest:"This is incom"});});

test("safety notice and held lines carry no playback text",()=>{
  expect(parseFrame('{"type":"urgent"}').type).toBe("urgent");
  for(const reason of ["repeated_line","emergency_review"]){
    expect(parseFrame(JSON.stringify({type:"incomplete",reason,memory_saved:false})).reason).toBe(reason);
    expect(()=>parseFrame(JSON.stringify({type:"incomplete",reason,memory_saved:true}))).toThrow();
  }
});
