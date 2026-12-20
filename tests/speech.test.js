import {test,expect} from "bun:test";import {takeSentences,parseFrame} from "../web/speech.js";test("incremental sentence boundary",()=>{expect(takeSentences("Hello, sir. Next")).toEqual({parts:["Hello, sir."],rest:"Next"});expect(takeSentences("Next!",true)).toEqual({parts:["Next!"],rest:""});});test("reject unknown frames",()=>{expect(()=>parseFrame('{"type":"thinking"}')).toThrow();});test("do not emit incomplete token",()=>{expect(takeSentences("This is incom")).toEqual({parts:[],rest:"This is incom"});});

test("safety notice and held lines carry no playback text",()=>{
  expect(parseFrame('{"type":"urgent"}').type).toBe("urgent");
  for(const reason of ["repeated_line","emergency_review"]){
    expect(parseFrame(JSON.stringify({type:"incomplete",reason,memory_saved:false})).reason).toBe(reason);
    expect(()=>parseFrame(JSON.stringify({type:"incomplete",reason,memory_saved:true}))).toThrow();
  }
});

test("Studio frames carry bounded role text, holds never speak",()=>{
  const f={type:"scene",speaker:"employee",text:"More paperwork, excellent.",profile:"stock",model_digest:"observed"};
  expect(parseFrame(JSON.stringify(f))).toEqual(f);
  for(const change of [{speaker:"system"},{text:""},{text:"x".repeat(321)},{profile:"remote"}]){
    expect(()=>parseFrame(JSON.stringify({...f,...change}))).toThrow();
  }
  expect(parseFrame('{"type":"incomplete","reason":"studio_held","memory_saved":false}').text).toBeUndefined();
});
