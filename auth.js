/* =====================================================
   SENTIMENTOR · AUTHENTICATION ENGINE

   Version: 1.0

   Provider: Supabase
   Authentication: Email OTP
   Membership: Free

===================================================== */


/* =====================================================
   01 · SUPABASE CONFIGURATION
===================================================== */

const SM_AUTH_CONFIG = {

  url:
    "https://gaprpuusikhcqmdhxmzq.supabase.co",

  key:
    "sb_publishable__RNIQBF0gdmI55fl3P5lGQ_-qDZQxbP"

};


/* =====================================================
   02 · GLOBAL AUTHENTICATION STATE
===================================================== */

const AUTH_STATE = {

  initialized:false,

  loading:false,

  isMember:false,

  userId:null,

  email:null,

  session:null,

  user:null,

  error:null

};


let SM_SUPABASE = null;

let SM_AUTH_INIT_PROMISE = null;

let SM_AUTH_SUBSCRIPTION = null;


/* =====================================================
   03 · UPDATE AUTHENTICATION STATE
===================================================== */

function updateAuthState(session){

  const user =
    session?.user || null;

  AUTH_STATE.session =
    session || null;

  AUTH_STATE.user =
    user;

  AUTH_STATE.isMember =
    Boolean(user && user.email_confirmed_at);

  AUTH_STATE.userId =
    user?.id || null;

  AUTH_STATE.email =
    user?.email || null;


  console.log(

    "SENTIMENTOR · AUTH STATE",

    {
      isMember:AUTH_STATE.isMember,
      userId:AUTH_STATE.userId
    }

  );


  /* NOTIFY APPLICATION */

  window.dispatchEvent(

    new CustomEvent(

      "sentimentor:authchange",

      {
        detail:{

          isMember:AUTH_STATE.isMember,

          userId:AUTH_STATE.userId,

          email:AUTH_STATE.email

        }
      }

    )

  );

}


/* =====================================================
   04 · INITIALIZE AUTHENTICATION ENGINE
===================================================== */

async function initAuth(){

  if(AUTH_STATE.initialized){
    return true;
  }

  if(SM_AUTH_INIT_PROMISE){
    return SM_AUTH_INIT_PROMISE;
  }


  SM_AUTH_INIT_PROMISE = (async () => {

    AUTH_STATE.loading = true;

    AUTH_STATE.error = null;


    try {

      const { createClient } = await import(

        "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm"

      );


      /* CREATE CLIENT ONCE */

      if(!SM_SUPABASE){

        SM_SUPABASE = createClient(

          SM_AUTH_CONFIG.url,

          SM_AUTH_CONFIG.key,

          {
            auth:{

              persistSession:true,

              autoRefreshToken:true,

              detectSessionInUrl:true

            }
          }

        );

      }


      /* RESTORE EXISTING SESSION */

      const { data, error } =
        await SM_SUPABASE.auth.getSession();

      if(error){
        throw error;
      }


      AUTH_STATE.initialized = true;

      updateAuthState(data.session);


      /* LISTEN FOR AUTHENTICATION CHANGES */

      if(!SM_AUTH_SUBSCRIPTION){

        const { data:listener } =
          SM_SUPABASE.auth.onAuthStateChange(

            (event,session) => {

              console.log(
                "SENTIMENTOR · AUTH EVENT",
                event
              );

              updateAuthState(session);

            }

          );

        SM_AUTH_SUBSCRIPTION =
          listener.subscription;

      }


      console.log(
        "SENTIMENTOR · AUTH ENGINE READY"
      );

      return true;


    }catch(error){

      AUTH_STATE.initialized = false;

      AUTH_STATE.error =
        error.message || "Authentication unavailable";

      console.error(

        "SENTIMENTOR · AUTH INIT ERROR",

        AUTH_STATE.error

      );

      return false;


    }finally{

      AUTH_STATE.loading = false;

      SM_AUTH_INIT_PROMISE = null;

    }

  })();


  return SM_AUTH_INIT_PROMISE;

}


/* =====================================================
   05 · REQUEST EMAIL VERIFICATION CODE
===================================================== */

/* =====================================================
   05 · REQUEST EMAIL VERIFICATION CODE
===================================================== */

async function requestAuthOTP(
  email,
  mode = "signup"
){

  if(AUTH_STATE.loading){

    return {
      success:false,
      error:"Authentication busy"
    };

  }


  email =
    String(email || "")
      .trim()
      .toLowerCase();


  if(
    email.length > 254 ||
    !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
  ){

    return {
      success:false,
      error:"Invalid email address"
    };

  }


  const ready =
    await initAuth();

  if(!ready){

    return {
      success:false,
      error:AUTH_STATE.error
    };

  }


  AUTH_STATE.loading = true;

  AUTH_STATE.error = null;


  try {

    const { error } =
      await SM_SUPABASE.auth.signInWithOtp({

        email,

        options:{

          shouldCreateUser: mode === "signup"

        }

      });


    if(error){
      throw error;
    }


    console.log(
      "SENTIMENTOR · OTP SENT"
    );


    return {

      success:true,

      email

    };


  }catch(error){

    AUTH_STATE.error =
      error.message || "Unable to send verification code";


    return {

      success:false,

      error:AUTH_STATE.error

    };


  }finally{

    AUTH_STATE.loading = false;

  }

}


/* =====================================================
   06 · VERIFY EMAIL CODE
===================================================== */

async function verifyAuthOTP(email,token){

  if(AUTH_STATE.loading){

    return {
      success:false,
      error:"Authentication busy"
    };

  }


  email =
    String(email || "")
      .trim()
      .toLowerCase();

  token =
    String(token || "")
      .replace(/\s/g,"");


  if(!/^\d{6}$/.test(token)){

    return {
      success:false,
      error:"Invalid verification code"
    };

  }


  const ready =
    await initAuth();

  if(!ready){

    return {
      success:false,
      error:AUTH_STATE.error
    };

  }


  AUTH_STATE.loading = true;

  AUTH_STATE.error = null;


  try {

    const { data,error } =
      await SM_SUPABASE.auth.verifyOtp({

        email,

        token,

        type:"email"

      });


    if(error){
      throw error;
    }


    if(
      !data.session ||
      !data.user?.email_confirmed_at
    ){
      throw new Error(
        "Verified member session unavailable"
      );
    }


    updateAuthState(data.session);


    return {

      success:true,

      isMember:AUTH_STATE.isMember,

      userId:AUTH_STATE.userId,

      email:AUTH_STATE.email

    };


  }catch(error){

    AUTH_STATE.error =
      error.message || "Verification failed";


    return {

      success:false,

      error:AUTH_STATE.error

    };


  }finally{

    AUTH_STATE.loading = false;

  }

}


/* =====================================================
   07 · LOGOUT
===================================================== */

async function logoutAuth(){

  if(AUTH_STATE.loading){

    return {
      success:false,
      error:"Authentication busy"
    };

  }


  const ready =
    await initAuth();

  if(!ready){

    return {
      success:false,
      error:AUTH_STATE.error
    };

  }


  AUTH_STATE.loading = true;

  AUTH_STATE.error = null;


  try {

    const { error } =
      await SM_SUPABASE.auth.signOut({

        scope:"local"

      });


    if(error){
      throw error;
    }


    updateAuthState(null);


    console.log(
      "SENTIMENTOR · MEMBER LOGGED OUT"
    );


    return {
      success:true
    };


  }catch(error){

    AUTH_STATE.error =
      error.message || "Logout failed";


    return {

      success:false,

      error:AUTH_STATE.error

    };


  }finally{

    AUTH_STATE.loading = false;

  }

}


/* =====================================================
   08 · MEMBERSHIP HELPERS
===================================================== */

function isMember(){

  return AUTH_STATE.isMember === true;

}


function getMemberId(){

  return isMember()
    ? AUTH_STATE.userId
    : null;

}


function getMemberEmail(){

  return isMember()
    ? AUTH_STATE.email
    : null;

}
