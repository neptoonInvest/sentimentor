/* =====================================================
   NEPTOON WEALTH · SENTIMENTOR
   JOURNEY ENGINE
===================================================== */


/* =====================================================
   01 · GLOBAL JOURNEY STATE
===================================================== */

const JOURNEY_STATE = {

  loaded: false,

  loading: false,

  error: null,

  userId: null,

  updatedAt: null,

  journeys: [],

  maxJourneys: 5

};

let JOURNEY_REQUEST_ID = 0;


/* =====================================================
   02 · RESET JOURNEY STATE
===================================================== */

function resetJourneyState(){

  JOURNEY_REQUEST_ID++;

  JOURNEY_STATE.loaded = false;

  JOURNEY_STATE.loading = false;

  JOURNEY_STATE.error = null;

  JOURNEY_STATE.userId = null;

  JOURNEY_STATE.updatedAt = null;

  JOURNEY_STATE.journeys = [];

}


/* =====================================================
   03 · LOAD MEMBER JOURNEYS
===================================================== */

async function loadJourneys(){

  if(!isMember() || !SM_SUPABASE){

    resetJourneyState();

    return false;

  }

  const userId = getMemberId();

  const requestId = ++JOURNEY_REQUEST_ID;

  if(JOURNEY_STATE.userId !== userId){

    JOURNEY_STATE.journeys = [];

    JOURNEY_STATE.loaded = false;

    JOURNEY_STATE.updatedAt = null;

  }

  JOURNEY_STATE.userId = userId;

  JOURNEY_STATE.loading = true;

  JOURNEY_STATE.error = null;


  try{

    const { data, error } = await SM_SUPABASE

      .from("sentimentor_journeys")

      .select("*")

      .order("created_at", {
        ascending: false
      });


    if(

      requestId !== JOURNEY_REQUEST_ID ||

      getMemberId() !== userId

    ){

      return false;

    }


    if(error){

      throw error;

    }


    JOURNEY_STATE.journeys = data || [];

    JOURNEY_STATE.loaded = true;

    JOURNEY_STATE.updatedAt =
      new Date().toISOString();


    console.log(

      "SENTIMENTOR · JOURNEYS LOADED",

      JOURNEY_STATE.journeys.length

    );


    return true;


  }catch(error){

    if(requestId === JOURNEY_REQUEST_ID){

      JOURNEY_STATE.error = error.message;

      JOURNEY_STATE.loaded = false;

      console.error(

        "SENTIMENTOR · JOURNEY ERROR",

        error

      );

    }

    return false;


  }finally{

    if(requestId === JOURNEY_REQUEST_ID){

      JOURNEY_STATE.loading = false;

    }

  }

}


/* =====================================================
   04 · JOURNEY GETTERS
===================================================== */

function getJourneys(){

  return JOURNEY_STATE.journeys;

}


function getJourney(id){

  return JOURNEY_STATE.journeys.find(

    j => j.id === id

  ) || null;

}


function getJourneyStats(){

  const journeys = getJourneys();

  return {

    total: journeys.length,

    active: journeys.filter(

      j => j.is_monitoring_active

    ).length,

    reached: journeys.filter(

      j => j.is_target_hit

    ).length,

    available: Math.max(

      0,

      JOURNEY_STATE.maxJourneys - journeys.length

    )

  };

}


/* =====================================================
   05 · AUTHENTICATION LIFECYCLE
===================================================== */

window.addEventListener(

  "sentimentor:authchange",

  () => {

    if(

      !isMember() ||

      JOURNEY_STATE.userId !== getMemberId()

    ){

      resetJourneyState();

    }

  }

);


/* =====================================================
   06 · JOURNEY ACTIVATION STATE
===================================================== */

const JOURNEY_ACTIVATION = {

  loading: false,

  error: null

};


/* =====================================================
   07 · ACTIVATE JOURNEY
===================================================== */

async function activateJourney(payload){

  if(JOURNEY_ACTIVATION.loading){

    return {
      success: false,
      error: "ACTIVATION_IN_PROGRESS"
    };

  }


  if(!isMember() || !SM_SUPABASE){

    return {
      success: false,
      error: "MEMBERSHIP_REQUIRED"
    };

  }

/* CHECK AVAILABLE JOURNEY CAPACITY */

if(

  JOURNEY_STATE.loaded &&

  JOURNEY_STATE.userId === getMemberId() &&

  getJourneyStats().available === 0

){

  JOURNEY_ACTIVATION.error =
    "MAX_JOURNEYS_REACHED";

  return {

    success: false,

    error: "MAX_JOURNEYS_REACHED"

  };

}

   
  const userId = getMemberId();

  JOURNEY_ACTIVATION.loading = true;

  JOURNEY_ACTIVATION.error = null;


  try{

    const { data, error } =
      await SM_SUPABASE.functions.invoke(

        "activate-journey",

        { body: payload }

      );


    if(error){

      let message =
        error.message || "ACTIVATION_FAILED";

      if(error.context instanceof Response){

        try{

          const response =
            await error.context.json();

          message =
            response.error || message;

        }catch{}

      }

      throw new Error(message);

    }


    if(!data?.success || !data?.journey){

      throw new Error(
        data?.error || "ACTIVATION_FAILED"
      );

    }


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    const refreshed = await loadJourneys();


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    console.log(

      "SENTIMENTOR · JOURNEY ACTIVATED",

      data.journey.id

    );


    return {

      success: true,

      journey: data.journey,

      refreshed

    };


  }catch(error){

    JOURNEY_ACTIVATION.error =
      error.message;


    console.error(

      "SENTIMENTOR · ACTIVATION ERROR",

      error.message

    );


    return {

      success: false,

      error: error.message

    };


  }finally{

    JOURNEY_ACTIVATION.loading = false;

  }

}
/* =====================================================
   08 · JOURNEY CLOSE STATE
===================================================== */

const JOURNEY_CLOSE = {

  loading: false,

  error: null,

  journeyId: null

};


/* =====================================================
   09 · CLOSE JOURNEY
===================================================== */

async function closeJourney(journeyId){

  if(JOURNEY_CLOSE.loading){

    return {
      success: false,
      error: "CLOSE_IN_PROGRESS"
    };

  }


  if(!isMember() || !SM_SUPABASE){

    return {
      success: false,
      error: "MEMBERSHIP_REQUIRED"
    };

  }


  const userId = getMemberId();

  JOURNEY_CLOSE.loading = true;

  JOURNEY_CLOSE.error = null;

  JOURNEY_CLOSE.journeyId = journeyId;


  try{

    const { data, error } =

      await SM_SUPABASE.functions.invoke(

        "close-journey",

        {

          body: { journeyId }

        }

      );


    if(error){

      let message =
        error.message || "CLOSE_JOURNEY_FAILED";

      if(error.context instanceof Response){

        try{

          const response =
            await error.context.json();

          message =
            response.error || message;

        }catch{}

      }

      throw new Error(message);

    }


    if(!data?.success){

      throw new Error(

        data?.error || "CLOSE_JOURNEY_FAILED"

      );

    }


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    /* REMOVE FROM LOCAL STATE */

    JOURNEY_STATE.journeys =

      JOURNEY_STATE.journeys.filter(

        j => j.id !== journeyId

      );


    /* REFRESH DATABASE STATE */

    const refreshed = await loadJourneys();


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    console.log(

      "SENTIMENTOR · JOURNEY CLOSED",

      journeyId

    );


    return {

      success: true,

      journeyId,

      refreshed

    };


  }catch(error){

    JOURNEY_CLOSE.error =
      error.message;


    console.error(

      "SENTIMENTOR · CLOSE ERROR",

      error.message

    );


    return {

      success: false,

      error: error.message

    };


  }finally{

    JOURNEY_CLOSE.loading = false;

    JOURNEY_CLOSE.journeyId = null;

  }

}

/* =====================================================
   10 · JOURNEY MODIFICATION STATE
===================================================== */

/* =====================================================
   10 · JOURNEY MODIFICATION STATE
===================================================== */

const JOURNEY_MODIFY = {

  loading: false,

  error: null,

  journeyId: null

};


/* =====================================================
   11 · MODIFY JOURNEY TARGET
===================================================== */

async function modifyJourneyTarget(

  journeyId,

  targetPercentage

){

  if(JOURNEY_MODIFY.loading){

    return {
      success: false,
      error: "MODIFICATION_IN_PROGRESS"
    };

  }


  if(!isMember() || !SM_SUPABASE){

    return {
      success: false,
      error: "MEMBERSHIP_REQUIRED"
    };

  }


  const journey = getJourney(journeyId);


  if(!journey){

    return {
      success: false,
      error: "JOURNEY_NOT_FOUND"
    };

  }


  if(

    typeof targetPercentage !== "number" ||

    !Number.isFinite(targetPercentage) ||

    targetPercentage < -50 ||

    targetPercentage > 50 ||

    targetPercentage === 0

  ){

    return {
      success: false,
      error: "INVALID_TARGET_PERCENTAGE"
    };

  }


  const userId = getMemberId();

  JOURNEY_MODIFY.loading = true;

  JOURNEY_MODIFY.error = null;

  JOURNEY_MODIFY.journeyId = journeyId;


  try{

    const { data, error } =

      await SM_SUPABASE.functions.invoke(

        "modify-journey-target",

        {

          body: {

            journeyId,

            targetPercentage,

            expectedRevision:
              journey.target_revision

          }

        }

      );


    if(error){

      let message =
        error.message || "TARGET_MODIFICATION_FAILED";


      if(error.context instanceof Response){

        try{

          const response =
            await error.context.json();

          message =
            response.error || message;

        }catch{}

      }

      throw new Error(message);

    }


    if(!data?.success || !data?.journey){

      throw new Error(

        data?.error || "TARGET_MODIFICATION_FAILED"

      );

    }


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    /* UPDATE LOCAL JOURNEY STATE */

    JOURNEY_STATE.journeys =

      JOURNEY_STATE.journeys.map(j =>

        j.id === journeyId

          ? data.journey

          : j

      );


    /* REFRESH DATABASE STATE */

    const refreshed = await loadJourneys();


    if(getMemberId() !== userId){

      return {
        success: false,
        error: "MEMBER_CHANGED"
      };

    }


    console.log(

      "SENTIMENTOR · TARGET MODIFIED",

      {

        journeyId,

        changed: data.changed,

        targetNAV: data.journey.target_nav,

        revision: data.journey.target_revision

      }

    );


    return {

      success: true,

      changed: data.changed,

      journey: data.journey,

      refreshed

    };


  }catch(error){

    JOURNEY_MODIFY.error =
      error.message;


    console.error(

      "SENTIMENTOR · TARGET MODIFICATION ERROR",

      error.message

    );


    return {

      success: false,

      error: error.message

    };


  }finally{

    JOURNEY_MODIFY.loading = false;

    JOURNEY_MODIFY.journeyId = null;

  }

}

/* =====================================================
   END · JOURNEY ENGINE
===================================================== */
