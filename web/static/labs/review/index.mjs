export function createReview(){
  let pending=null;
  function valid(s){return typeof s==="string"&&/^[A-Za-z0-9_-]{1,64}$/.test(s)}
  return Object.freeze({
    propose(action,target){
      pending=null;
      if(!["highlight","preview","scroll"].includes(action)||!valid(target)) throw new TypeError("Unsupported proposal");
      pending=Object.freeze({action,target});
      return pending;
    },
    cancel(){pending=null},
    decide(proposal,currentTarget,approved){
      const prior=pending;
      pending=null;
      return prior!==null&&proposal===prior&&currentTarget===prior.target&&approved===true?"accepted":"rejected";
    }
  });
}