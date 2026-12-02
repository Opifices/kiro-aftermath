// A review only owns its result while its captured input generation is current.
export function createReviewController(inspect, publish){
 let generation=0;
 return {
  invalidate(){generation++;publish({result:null,error:'',busy:false})},
  async review(text){
   const current=++generation;
   publish({result:null,error:'',busy:true});
   try{const result=await inspect(text);if(current===generation)publish({result,error:'',busy:false})}
   catch(e){if(current===generation)publish({result:null,error:e.message||String(e),busy:false})}
  }
 }
}
