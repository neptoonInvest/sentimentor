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
