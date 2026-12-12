/* =====================================================
   NEPTOON WEALTH · SENTIMENTOR
   FINANCIAL ENGINE
===================================================== */


/* =====================================================
   01 · ENDPOINTS
===================================================== */

const SM_ENDPOINTS = {

  portfolios: "./systemFixedPortfolios.json",

  instruments: "./systemInstrumentNAV.json",

  models: "./systemModelNAV.json",

  marketPulse: "./market_pulse.json"

};


/* =====================================================
   02 · GLOBAL FINANCIAL STATE
===================================================== */

const SM_STATE = {

  loaded: false,

  loading: false,

  error: null,

  updatedAt: null,

  lastValuationDate: null,

  portfolios: [],

  instruments: null,

  models: null,

  marketPulse: null,

  objTodayInstruments: {},

  objTodayModels: {},

  objTodayBenchmark: null

};


/* =====================================================
   03 · NUMERIC VALIDATION
===================================================== */

function smValidPrice(value){

  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    value > 0
  );

}


/* =====================================================
   04 · FETCH JSON
===================================================== */

async function smFetchJSON(url){

  const response = await fetch(

    url,

    { cache: "no-store" }

  );

  if(!response.ok){

    throw new Error(
      `${url} · HTTP ${response.status}`
    );

  }

  return response.json();

}


/* =====================================================
   05 · QUOTE TIMESTAMP TO DATE
===================================================== */

function smQuoteDate(timestamp){

  if(!smValidPrice(timestamp)){

    return null;

  }

  const date = new Date(timestamp * 1000);

  if(!Number.isFinite(date.getTime())){

    return null;

  }

  return date.toISOString().slice(0, 10);

}


/* =====================================================
   06 · VALIDATE DATABASES
===================================================== */

function smValidateData(
  portfolios,
  instruments,
  models,
  marketPulse
){

  if(
    !Array.isArray(portfolios.arrayPortfolios) ||
    portfolios.arrayPortfolios.length !== 26
  ){

    throw new Error(
      "Invalid portfolio database"
    );

  }

  if(
    instruments.version !== "2.0" ||
    models.version !== "2.0"
  ){

    throw new Error(
      "Invalid NAV database version"
    );

  }

  if(
    instruments.referenceCurrency !== "EUR" ||
    models.referenceCurrency !== "EUR"
  ){

    throw new Error(
      "Invalid reference currency"
    );

  }

  if(
    instruments.fxAdjustment !== "USD-only" ||
    models.fxAdjustment !== "USD-only"
  ){

    throw new Error(
      "Invalid FX convention"
    );

  }

  if(
    !instruments.objInstruments ||
    !instruments.objReferences ||
    !models.objModels ||
    !models.objReferences ||
    !marketPulse.quotes
  ){

    throw new Error(
      "Incomplete financial databases"
    );

  }

  if(
    Object.keys(instruments.errors || {}).length ||
    Object.keys(models.errors || {}).length
  ){

    throw new Error(
      "Unresolved NAV database errors"
    );

  }

  if(
    models.instrumentDataUpdatedAt !==
    instruments.updatedAt
  ){

    throw new Error(
      "Instrument and model databases not synchronized"
    );

  }

  if(
    marketPulse.fxQuoteConvention !== "USD per EUR"
  ){

    throw new Error(
      "Invalid Market Pulse FX convention"
    );

  }

}


/* =====================================================
   07 · RESOLVE INCREMENTAL MARKET PRICE
===================================================== */

function smResolvePrice(
  quote,
  anchorPrice,
  anchorDate,
  valuationDate
){

  const result = {

    price: anchorPrice,

    timestamp: null,

    date: anchorDate,

    status: "carried",

    updated: false,

    usable: true

  };

  if(
    !quote ||
    !smValidPrice(quote.realtimePrice)
  ){

    result.status = "missing";

    result.usable = false;

    return result;

  }

  const quoteDate = smQuoteDate(
    quote.timestamp
  );

  if(!quoteDate){

    result.status = "invalid-timestamp";

    result.usable = false;

    return result;

  }

  if(quoteDate < anchorDate){

    result.status = "older-than-anchor";

    result.usable = false;

    return result;

  }

  /*
    Already included in permanent history.
  */

  if(quoteDate <= valuationDate){

    result.status = "historical";

    return result;

  }

  if(quoteDate > SM_STATE.updatedAt.slice(0,10)){

    result.status = "future-quote";

    result.usable = false;

    return result;

  }

  result.price = quote.realtimePrice;

  result.timestamp = quote.timestamp;

  result.date = quoteDate;

  result.status = "updated";

  result.updated = true;

  return result;

}


/* =====================================================
   08 · CALCULATE TODAY INSTRUMENTS
===================================================== */

function calculateTodayInstruments(){

  const references =
    SM_STATE.instruments.objReferences;

  const quotes =
    SM_STATE.marketPulse.quotes;

  const fxQuote =
    quotes["EURUSD.FOREX"];

  const valuationDate =
    SM_STATE.lastValuationDate;

  const output = {};


  for(const [ticker, reference] of
    Object.entries(references)
  ){

    if(
      !smValidPrice(reference.lastClose) ||
      !smValidPrice(reference.lastNAVLocal) ||
      !smValidPrice(reference.lastNAVEUR)
    ){

      throw new Error(
        `${ticker} · Invalid NAV anchor`
      );

    }


    /* ---------------------------------------------
       LOCAL MARKET PRICE
    --------------------------------------------- */

    const local = smResolvePrice(

      quotes[ticker],

      reference.lastClose,

      reference.lastPriceDate,

      valuationDate

    );


    /* ---------------------------------------------
       CORPORATE ACTION / PRICE ANCHOR GUARD

       A mismatched previous close can indicate
       a split, missing session or another
       price-basis inconsistency.
    --------------------------------------------- */

/* ---------------------------------------------
   CORPORATE ACTION / PRICE ANCHOR
--------------------------------------------- */

const quote = quotes[ticker];

let returnAnchor = reference.lastClose;

if(local.updated){

  const previousClose = quote.previousClose;

  if(!smValidPrice(previousClose)){

    local.price = reference.lastClose;
    local.updated = false;
    local.usable = false;
    local.date = reference.lastPriceDate;
    local.timestamp = null;
    local.status = "invalid-price-anchor";

  }else{

    returnAnchor = previousClose;

  }

}


/* ---------------------------------------------
   LOCAL RETURN
--------------------------------------------- */

const retLocal =
  local.price / returnAnchor - 1;

  
    /* ---------------------------------------------
       FX RETURN
    --------------------------------------------- */

    let retFX = 0;

    let fx = {

      price: reference.lastEURUSD,

      updated: false,

      usable: true,

      timestamp: null,

      date: reference.lastFXDate,

      status: "not-required"

    };


    if(reference.isUSD){

      if(
        !smValidPrice(reference.lastEURUSD)
      ){

        throw new Error(
          `${ticker} · Invalid FX anchor`
        );

      }

      fx = smResolvePrice(

        fxQuote,

        reference.lastEURUSD,

        reference.lastFXDate,

        valuationDate

      );

      retFX =

        reference.lastEURUSD /

        fx.price - 1;

    }


    /* ---------------------------------------------
       COMBINED EUR RETURN
    --------------------------------------------- */

    const retEUR =

      (1 + retLocal) *

      (1 + retFX) - 1;


    /* ---------------------------------------------
       INDICATIVE NAV
    --------------------------------------------- */

    const navLocal =

      reference.lastNAVLocal *

      (1 + retLocal);


    const navEUR =

      reference.lastNAVEUR *

      (1 + retEUR);


    const updated =

      local.updated ||

      fx.updated;


const pendingRecovery =

  reference.pendingPriceRecovery === true;


const usable =

  local.usable &&

  fx.usable &&

  !pendingRecovery &&
  (local.updated || !(SM_STATE.instruments.objUnavailableReturns?.[ticker] || []).includes(valuationDate));


    const dates = [

      valuationDate,

      local.date,

      fx.updated ? fx.date : null

    ].filter(Boolean).sort();


    /* ---------------------------------------------
       TODAY OBJECT
    --------------------------------------------- */

    output[ticker] = {

      tickerExchange: ticker,

      date: dates[dates.length - 1],

      baseDate: valuationDate,

      priceLocal: local.price,

      eurusd: fx.price,

      retDailyAdjClose_Local: retLocal,

      retDailyEUR_FX: retFX,

      retDailyAdjClose_EUR: retEUR,

      navLocal,

      navEUR,

      priceTimestamp: local.timestamp,

      fxTimestamp: fx.timestamp,

     priceStatus: pendingRecovery

  ? "pending-price-recovery"

  : local.status,

      fxStatus: fx.status,

      updated,

      usable,

      indicative: true

    };

  }

  SM_STATE.objTodayInstruments = output;

  console.log(

    "SENTIMENTOR · TODAY INSTRUMENTS",

    Object.keys(output).length

  );

  return output;

}


/* =====================================================
   09 · CALCULATE TODAY MODELS
===================================================== */

function calculateTodayModels(){

  const output = {};

  const todayInstruments =
    SM_STATE.objTodayInstruments;

  const references =
    SM_STATE.models.objReferences;


  for(const portfolio of SM_STATE.portfolios){

    const modelNo = portfolio.modelNo;

    const reference = references[modelNo];

    const isST =
      modelNo >= 0 &&
      modelNo <= 13;


    if(
      !reference ||
      !smValidPrice(reference.lastNAVEUR)
    ){

      throw new Error(
        `Model ${modelNo} · Invalid NAV anchor`
      );

    }


    let retEUR = 0;

    let totalWeight = 0;

    let updated = false;

    let usable = true;

    let date =
      reference.lastValuationDate;


    const holdings = [];

    const issues = [];

    const substitutions = [];


    /* ---------------------------------------------
       INSTRUMENT RETURN AVAILABILITY
    --------------------------------------------- */

    function isAvailable(ticker){

      const row = todayInstruments[ticker];

      return (

        row?.usable === true &&

        row.baseDate ===
          reference.lastValuationDate &&

        Number.isFinite(
          row.retDailyAdjClose_EUR
        ) &&

        row.retDailyAdjClose_EUR > -1

      );

    }


    /* ---------------------------------------------
       ST · BUILD AVAILABLE STRATEGIC BENCH
    --------------------------------------------- */

    const reserves = [];

    const used = new Set(

      portfolio.arrayHoldings.map(
        h => h.tickerExchange
      )

    );


    if(isST){

      for(const reserve of
        portfolio.arrayFallbacks || []
      ){

        const ticker =
          reserve.tickerExchange;

        if(
          !used.has(ticker) &&
          isAvailable(ticker)
        ){

          reserves.push(reserve);

          used.add(ticker);

        }

      }

    }


    /* ---------------------------------------------
       FIXED-WEIGHT MODEL RETURN
    --------------------------------------------- */

    for(const holding of portfolio.arrayHoldings){

      const originalTicker =
        holding.tickerExchange;

      const weight =
        holding.weight;


      if(!smValidPrice(weight)){

        throw new Error(
          `Model ${modelNo} · Invalid weight ${originalTicker}`
        );

      }


      totalWeight += weight;

      let ticker = originalTicker;


      /* -------------------------------------------
         ST · PURE 1:1 PLAYER ROTATION
      ------------------------------------------- */

      if(
        isST &&
        !isAvailable(ticker) &&
        reserves.length
      ){

        const reserve =
          reserves.shift();

        ticker =
          reserve.tickerExchange;

        substitutions.push({

          out: originalTicker,

          in: ticker,

          weight

        });

      }


      const instrument =
        todayInstruments[ticker];

      const instrumentUsable =
        isAvailable(ticker);


      /* -------------------------------------------
         UNAVAILABLE POSITION
      ------------------------------------------- */

      if(!instrumentUsable){

        usable = false;

        issues.push(ticker);

        holdings.push({

          tickerExchange: ticker,

          originalTicker,

          weight,

          retDailyAdjClose_EUR: null,

          contribution: null,

          usable: false,

          substituted:
            ticker !== originalTicker

        });

        continue;

      }


      /* -------------------------------------------
         VALID WEIGHTED CONTRIBUTION
      ------------------------------------------- */

      const contribution =

        weight *

        instrument.retDailyAdjClose_EUR;


      retEUR += contribution;


      if(instrument.updated){

        updated = true;

      }


      if(instrument.date > date){

        date = instrument.date;

      }


      holdings.push({

        tickerExchange: ticker,

        originalTicker,

        weight,

        retDailyAdjClose_EUR:
          instrument.retDailyAdjClose_EUR,

        contribution,

        usable: true,

        substituted:
          ticker !== originalTicker

      });

    }


    /* ---------------------------------------------
       WEIGHT VALIDATION
    --------------------------------------------- */

    if(Math.abs(totalWeight - 1) > 0.000001){

      throw new Error(
        `Model ${modelNo} · Invalid total weight`
      );

    }


    /* ---------------------------------------------
       BLOCK INCOMPLETE MODEL VALUATION
    --------------------------------------------- */

    if(!usable){

      retEUR = 0;

      updated = false;

      date =
        reference.lastValuationDate;

    }


    /* ---------------------------------------------
       TODAY MODEL NAV
    --------------------------------------------- */

    const navEUR =

      reference.lastNAVEUR *

      (1 + retEUR);


    output[modelNo] = {

      modelNo,

      modelLabel: portfolio.modelLabel,

      mood: portfolio.mood,

      date,

      baseDate:
        reference.lastValuationDate,

      retDailyAdjClose_EUR: retEUR,

      navEUR,

      totalReturnEUR:
        navEUR / 100 - 1,

      updated,

      usable,

      issues,

      indicative: true,

      holdings,

      substitutions

    };

  }


  SM_STATE.objTodayModels = output;

  SM_STATE.objTodayBenchmark =

    todayInstruments["EUNL.XETRA"];


  console.log(

    "SENTIMENTOR · TODAY MODELS",

    Object.keys(output).length

  );


  return output;

}

/* =====================================================
   10 · UNIVERSAL NAV HISTORY GETTER
===================================================== */

function getNAVHistory(
  type,
  id,
  includeToday = true
){

  if(!SM_STATE.loaded){

    return [];

  }

  let source = [];

  let today = null;

  let columns = [];


  /* -----------------------------------------------
     MODEL HISTORY
  ----------------------------------------------- */

  if(type === "model"){

    source =
      SM_STATE.models.objModels[id] || [];

    today =
      SM_STATE.objTodayModels[id];

    columns =
      SM_STATE.models.columns;

  }


  /* -----------------------------------------------
     INSTRUMENT HISTORY
  ----------------------------------------------- */

  else if(type === "instrument"){

    source =
      SM_STATE.instruments.objInstruments[id] || [];

    today =
      SM_STATE.objTodayInstruments[id];

    columns =
      SM_STATE.instruments.columns;

  }


  /* -----------------------------------------------
     BENCHMARK HISTORY
  ----------------------------------------------- */

  else if(type === "benchmark"){

    source =

      SM_STATE.models.objBenchmark[
        "EUNL.XETRA"
      ] || [];

    today =
      SM_STATE.objTodayBenchmark;

    columns =
      SM_STATE.models.columns;

  }

  else{

    return [];

  }


  /* -----------------------------------------------
     NORMALIZE HISTORY
  ----------------------------------------------- */

  const idxDate =
    columns.indexOf("date");

  const idxReturn =
    columns.indexOf("retDailyAdjClose_EUR");

  const idxNAV =
    columns.indexOf("navEUR");


  const unavailable = new Set(type === "model"
    ? Object.keys(SM_STATE.models.objUnavailableModels?.[id] || {})
    : type === "benchmark"
      ? (SM_STATE.models.objUnavailableBenchmarkDates || [])
      : (SM_STATE.instruments.objUnavailableReturns?.[id] || []));

  const history = source.map(row => ({
    valuationAvailable: !unavailable.has(row[idxDate]),

    date: row[idxDate],

    retDailyAdjClose_EUR:
      row[idxReturn],

    navEUR:
      row[idxNAV],

    indicative: false

  }));


  /* -----------------------------------------------
     TEMPORARY TODAY EXTENSION

     Never mutate the permanent source history.
  ----------------------------------------------- */

  const lastDate =

    history[history.length - 1]?.date;


  if(

    includeToday &&

    today &&

    today.updated &&

    today.usable &&

    lastDate &&

    today.date > lastDate

  ){

    history.push({

      date: today.date,

      retDailyAdjClose_EUR:
        today.retDailyAdjClose_EUR,

      navEUR:
        today.navEUR,

      indicative: true,
      valuationAvailable: true
    });
  }
  return history;

}


/* =====================================================
   11 · UNIVERSAL CURRENT NAV GETTER
===================================================== */

function getCurrentNAV(type, id){

  const history = getNAVHistory(

    type,

    id,

    true

  );

  return history[history.length - 1] || null;

}


/* =====================================================
   12 · LOAD COMPLETE FINANCIAL ENGINE
===================================================== */

async function loadSentiMentorData(){

  if(SM_STATE.loading){

    return false;

  }

  SM_STATE.loading = true;

  SM_STATE.loaded = false;

  SM_STATE.error = null;


  try{


    /* ---------------------------------------------
       PARALLEL DATABASE FETCH
    --------------------------------------------- */

    const [

      portfolios,

      instruments,

      models,

      marketPulse

    ] = await Promise.all([

      smFetchJSON(SM_ENDPOINTS.portfolios),

      smFetchJSON(SM_ENDPOINTS.instruments),

      smFetchJSON(SM_ENDPOINTS.models),

      smFetchJSON(SM_ENDPOINTS.marketPulse)

    ]);


    /* ---------------------------------------------
       VALIDATE
    --------------------------------------------- */

    smValidateData(

      portfolios,

      instruments,

      models,

      marketPulse

    );


    /* ---------------------------------------------
       POPULATE GLOBAL STATE
    --------------------------------------------- */

    SM_STATE.portfolios =
      portfolios.arrayPortfolios;

    SM_STATE.instruments =
      instruments;

    SM_STATE.models =
      models;

    SM_STATE.marketPulse =
      marketPulse;

    SM_STATE.lastValuationDate =
      models.lastValuationDate;

    SM_STATE.updatedAt =
      new Date().toISOString();


    /* ---------------------------------------------
       CALCULATE TODAY
    --------------------------------------------- */

    calculateTodayInstruments();

    calculateTodayModels();


    /* ---------------------------------------------
       ENGINE READY
    --------------------------------------------- */

    SM_STATE.loaded = true;

    console.log(

      "SENTIMENTOR · FINANCIAL ENGINE READY",

      {

        portfolios:
          SM_STATE.portfolios.length,

        instruments:
          Object.keys(
            SM_STATE.objTodayInstruments
          ).length,

        models:
          Object.keys(
            SM_STATE.objTodayModels
          ).length,

        lastValuationDate:
          SM_STATE.lastValuationDate,

        marketPulseUpdatedAt:
          marketPulse.updatedAt

      }

    );

    return true;

  }

  catch(error){

    SM_STATE.error = error.message;

    console.error(

      "SENTIMENTOR · ENGINE ERROR",

      error

    );

    return false;

  }

  finally{

    SM_STATE.loading = false;

  }

}

/* =====================================================
   13 · CUSTOM PORTFOLIO HISTORY · FLEX
===================================================== */

function customHistory(holdings){

  const total = holdings.reduce(
    (sum,h) => sum + h.weight,
    0
  );

  if(!total) return [];

  const series = holdings.map(h => ({

    ticker: h.tickerExchange,

    weight: h.weight / total,

    rows: getNAVHistory(
      'instrument',
      h.tickerExchange,
      false
    )

  }));


  /* ---------------------------------------------
  HISTORICAL NAV · FLEX WEIGHT NORMALIZATION
  --------------------------------------------- */

  if(series.some(s => !s.rows.length)) return [];

  const maps = series.map(s =>
    new Map(s.rows.map(r => [r.date,r]))
  );

  const dates = series[0].rows
    .map(r => r.date)
    .filter(d => maps.every(m => m.has(d)));


  /* ---------------------------------------------
     HISTORICAL FLEX · AVAILABILITY NORMALIZATION
  --------------------------------------------- */

  const unavailableReturns =
    SM_STATE.instruments.objUnavailableReturns || {};

  const unavailableSets = series.map(s =>
    new Set(unavailableReturns[s.ticker] || [])
  );

  let nav = 100;

  const result = dates.map((date,i) => {

    let weightedReturn = 0;

    let validWeight = 0;

    if(i > 0){

      for(let j = 0; j < series.length; j++){

        const s = series[j];

        const row = maps[j].get(date);

        /* EXCLUDE MISSING AND RECOVERY DAYS */

        if(
          unavailableSets[j].has(date) ||
          !row ||
          !Number.isFinite(s.weight) ||
          s.weight <= 0 ||
          !Number.isFinite(row.retDailyAdjClose_EUR) ||
          row.retDailyAdjClose_EUR <= -1
        ){

          continue;

        }

        weightedReturn +=
          s.weight * row.retDailyAdjClose_EUR;

        validWeight += s.weight;

      }

    }

    /* NORMALIZE AVAILABLE WEIGHTS */

    const r = validWeight > 0
      ? weightedReturn / validWeight
      : 0;

    nav *= 1 + r;

    return {
      date,
      navEUR: nav,
      retDailyAdjClose_EUR: r,
      valuationAvailable: i === 0 || validWeight > 0,
      indicative: false
    };

  });



  /* ---------------------------------------------
     INDICATIVE NAV · FLEX WEIGHT NORMALIZATION
  --------------------------------------------- */

  const last = result.at(-1);

  if(!last) return result;

  let weightedReturn = 0;

  let validWeight = 0;

  let updated = false;

  let date = last.date;


  for(const s of series){

    const instrument =
      SM_STATE.objTodayInstruments[s.ticker];


    /* EXCLUDE UNUSABLE INSTRUMENTS */

    if(
      !instrument ||
      instrument.usable !== true ||
      instrument.baseDate !== last.date ||
      !Number.isFinite(s.weight) ||
      s.weight <= 0 ||
      !Number.isFinite(
        instrument.retDailyAdjClose_EUR
      ) ||
      instrument.retDailyAdjClose_EUR <= -1
    ){

      continue;

    }


    /* ACCUMULATE AVAILABLE RETURNS AND WEIGHTS */

    weightedReturn +=

      s.weight *

      instrument.retDailyAdjClose_EUR;

    validWeight += s.weight;


    if(instrument.updated){

      updated = true;

    }

    if(instrument.date > date){

      date = instrument.date;

    }

  }


  /* ---------------------------------------------
     APPEND NORMALIZED INDICATIVE RETURN
  --------------------------------------------- */

  if(
    validWeight > 0 &&
    updated &&
    date > last.date
  ){

    const r = weightedReturn / validWeight;

    result.push({

      date,

      navEUR: nav * (1 + r),
      retDailyAdjClose_EUR: r,
      valuationAvailable: true,
      indicative: true

    });

  }

  return result;

}
