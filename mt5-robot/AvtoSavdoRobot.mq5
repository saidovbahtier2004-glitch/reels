//+------------------------------------------------------------------+
//| AvtoSavdoRobot.mq5                                               |
//| MetaTrader 5 uchun avtomatik savdo roboti (Expert Advisor)       |
//| Strategiya: EMA kesishuvi + RSI filtri, ATR asosida SL/TP,       |
//| risk foizi bo'yicha lot, breakeven va trailing stop.             |
//+------------------------------------------------------------------+
#property copyright "AvtoSavdoRobot"
#property version   "1.00"
#property description "Robot o'zi bitim ochadi, o'zi boshqaradi va o'zi yopadi."
#property description "Avval DEMO hisobda va Strategy Tester'da sinab ko'ring!"

#include <Trade\Trade.mqh>

//--- Kirish parametrlari
input group "=== Strategiya ==="
input ENUM_TIMEFRAMES InpTF            = PERIOD_H1; // Signal taymfreymi
input int             InpFastEMA       = 20;        // Tez EMA davri
input int             InpSlowEMA       = 50;        // Sekin EMA davri
input int             InpRSIPeriod     = 14;        // RSI davri
input double          InpRSIBuyMax     = 70.0;      // BUY: RSI bundan past bo'lsin (50 dan yuqori)
input double          InpRSISellMin    = 30.0;      // SELL: RSI bundan yuqori bo'lsin (50 dan past)
input bool            InpCloseOnOpposite = true;    // Teskari signalda pozitsiyani yopish

input group "=== Risk boshqaruvi ==="
input double          InpRiskPercent   = 1.0;       // Har bitimga risk (% balansdan)
input double          InpFixedLot      = 0.0;       // Qat'iy lot (0 = risk % bo'yicha hisoblash)
input int             InpATRPeriod     = 14;        // ATR davri
input double          InpSL_ATR        = 1.5;       // Stop Loss = ATR x shu son
input double          InpTP_ATR        = 3.0;       // Take Profit = ATR x shu son (0 = TP yo'q)
input int             InpMaxSpread     = 30;        // Maksimal spred (punktda, 0 = tekshirmaslik)
input double          InpMaxDailyLossPct = 5.0;     // Kunlik maksimal zarar % (0 = o'chiq)

input group "=== Pozitsiyani boshqarish ==="
input bool            InpUseBreakeven  = true;      // Breakeven (SL ni kirish narxiga surish)
input double          InpBE_ATR        = 1.0;       // Breakeven: foyda ATR x shu songa yetganda
input bool            InpUseTrailing   = true;      // Trailing stop
input double          InpTrail_ATR     = 1.0;       // Trailing masofasi = ATR x shu son

input group "=== Savdo vaqti ==="
input bool            InpUseHours      = false;     // Faqat belgilangan soatlarda savdo
input int             InpStartHour     = 8;         // Boshlanish soati (server vaqti)
input int             InpEndHour       = 20;        // Tugash soati (server vaqti)

input group "=== Boshqa ==="
input ulong           InpMagic         = 20261209;  // Magic raqam (robot bitimlarini ajratish uchun)
input int             InpSlippage      = 20;        // Ruxsat etilgan sirpanish (punkt)

//--- Global o'zgaruvchilar
CTrade   trade;
int      hFast = INVALID_HANDLE;
int      hSlow = INVALID_HANDLE;
int      hRSI  = INVALID_HANDLE;
int      hATR  = INVALID_HANDLE;
datetime lastBarTime    = 0;
int      currentDay     = -1;
double   dayStartEquity = 0.0;
string   lastSignal     = "yo'q";

//+------------------------------------------------------------------+
int OnInit()
{
   if(InpFastEMA <= 0 || InpSlowEMA <= 0 || InpFastEMA >= InpSlowEMA)
   {
      Print("Xato: Tez EMA davri sekin EMA davridan kichik bo'lishi kerak.");
      return(INIT_PARAMETERS_INCORRECT);
   }
   if(InpSL_ATR <= 0 || InpTP_ATR < 0 || InpRiskPercent <= 0)
   {
      Print("Xato: SL/TP yoki risk parametrlari noto'g'ri.");
      return(INIT_PARAMETERS_INCORRECT);
   }

   hFast = iMA(_Symbol, InpTF, InpFastEMA, 0, MODE_EMA, PRICE_CLOSE);
   hSlow = iMA(_Symbol, InpTF, InpSlowEMA, 0, MODE_EMA, PRICE_CLOSE);
   hRSI  = iRSI(_Symbol, InpTF, InpRSIPeriod, PRICE_CLOSE);
   hATR  = iATR(_Symbol, InpTF, InpATRPeriod);

   if(hFast == INVALID_HANDLE || hSlow == INVALID_HANDLE ||
      hRSI  == INVALID_HANDLE || hATR  == INVALID_HANDLE)
   {
      Print("Xato: indikatorlarni yaratib bo'lmadi. Kod: ", GetLastError());
      return(INIT_FAILED);
   }

   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippage);
   trade.SetTypeFillingBySymbol(_Symbol);

   Print("AvtoSavdoRobot ishga tushdi: ", _Symbol, " ", EnumToString(InpTF));
   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   if(hFast != INVALID_HANDLE) IndicatorRelease(hFast);
   if(hSlow != INVALID_HANDLE) IndicatorRelease(hSlow);
   if(hRSI  != INVALID_HANDLE) IndicatorRelease(hRSI);
   if(hATR  != INVALID_HANDLE) IndicatorRelease(hATR);
   Comment("");
}

//+------------------------------------------------------------------+
//| Indikator buferidan oxirgi 3 ta qiymatni olish                   |
//| [0] = joriy (yopilmagan) sham, [1] = oxirgi yopilgan sham        |
//+------------------------------------------------------------------+
bool GetBuffer(const int handle, double &out[])
{
   ArraySetAsSeries(out, true);
   return(CopyBuffer(handle, 0, 0, 3, out) == 3);
}

//+------------------------------------------------------------------+
void UpdateDay()
{
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(dt.day_of_year != currentDay)
   {
      currentDay     = dt.day_of_year;
      dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
   }
}

bool DailyLossHit()
{
   if(InpMaxDailyLossPct <= 0 || dayStartEquity <= 0) return(false);
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   return((dayStartEquity - equity) / dayStartEquity * 100.0 >= InpMaxDailyLossPct);
}

bool InTradingHours()
{
   if(!InpUseHours) return(true);
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   if(InpStartHour < InpEndHour)
      return(dt.hour >= InpStartHour && dt.hour < InpEndHour);
   // Tunda o'tadigan sessiya (masalan 22 -> 6)
   return(dt.hour >= InpStartHour || dt.hour < InpEndHour);
}

bool SpreadOK()
{
   if(InpMaxSpread <= 0) return(true);
   return(SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) <= InpMaxSpread);
}

bool TradingAllowed()
{
   return(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED));
}

//+------------------------------------------------------------------+
//| Shu robotning shu simvoldagi pozitsiyasimi?                      |
//+------------------------------------------------------------------+
bool IsMyPosition(const ulong ticket)
{
   if(ticket == 0 || !PositionSelectByTicket(ticket)) return(false);
   if(PositionGetString(POSITION_SYMBOL) != _Symbol) return(false);
   if((ulong)PositionGetInteger(POSITION_MAGIC) != InpMagic) return(false);
   return(true);
}

int CountPositions(const ENUM_POSITION_TYPE type)
{
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(!IsMyPosition(ticket)) continue;
      if((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) == type) count++;
   }
   return(count);
}

void ClosePositions(const ENUM_POSITION_TYPE type)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(!IsMyPosition(ticket)) continue;
      if((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) != type) continue;
      if(trade.PositionClose(ticket))
         Print("Pozitsiya yopildi (teskari signal): #", ticket);
      else
         Print("Yopishda xato #", ticket, ": ", trade.ResultRetcode(), " ", trade.ResultRetcodeDescription());
   }
}

//+------------------------------------------------------------------+
//| Lot hajmini hisoblash                                            |
//+------------------------------------------------------------------+
double CalcLot(const double slDistance, const ENUM_ORDER_TYPE orderType, const double price)
{
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double step   = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step <= 0) step = 0.01;

   double lot;
   if(InpFixedLot > 0)
      lot = InpFixedLot;
   else
   {
      double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
      double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
      if(tickValue <= 0 || tickSize <= 0 || slDistance <= 0) return(0.0);

      double riskMoney  = AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPercent / 100.0;
      double lossPerLot = slDistance / tickSize * tickValue;
      lot = riskMoney / lossPerLot;
   }

   lot = MathFloor(lot / step) * step;

   if(lot < minLot)
   {
      if(InpFixedLot > 0)
         lot = minLot;
      else
      {
         Print("Bitim ochilmadi: berilgan risk uchun hisoblangan lot minimal lotdan (", minLot,
               ") kichik. Risk % ni oshiring yoki balansni ko'paytiring.");
         return(0.0);
      }
   }
   if(lot > maxLot) lot = maxLot;

   // Marja yetarlimi?
   double margin = 0.0;
   if(OrderCalcMargin(orderType, _Symbol, lot, price, margin) &&
      margin > AccountInfoDouble(ACCOUNT_MARGIN_FREE))
   {
      Print("Bitim ochilmadi: bo'sh marja yetarli emas. Kerak: ", margin);
      return(0.0);
   }

   int digits = (int)MathMax(0, MathCeil(-MathLog10(step)));
   return(NormalizeDouble(lot, digits));
}

//+------------------------------------------------------------------+
//| Bitim ochish                                                     |
//+------------------------------------------------------------------+
void OpenTrade(const bool isBuy, const double atr)
{
   double slDist = atr * InpSL_ATR;
   double tpDist = atr * InpTP_ATR;
   double minDist = (double)(SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) +
                             SymbolInfoInteger(_Symbol, SYMBOL_SPREAD)) * _Point;
   if(slDist < minDist) slDist = minDist;
   if(tpDist > 0 && tpDist < minDist) tpDist = minDist;

   double price = isBuy ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   ENUM_ORDER_TYPE type = isBuy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;

   double lot = CalcLot(slDist, type, price);
   if(lot <= 0) return;

   double sl, tp;
   bool ok;
   if(isBuy)
   {
      sl = NormalizeDouble(price - slDist, _Digits);
      tp = (tpDist > 0) ? NormalizeDouble(price + tpDist, _Digits) : 0.0;
      ok = trade.Buy(lot, _Symbol, 0.0, sl, tp, "AvtoRobot BUY");
   }
   else
   {
      sl = NormalizeDouble(price + slDist, _Digits);
      tp = (tpDist > 0) ? NormalizeDouble(price - tpDist, _Digits) : 0.0;
      ok = trade.Sell(lot, _Symbol, 0.0, sl, tp, "AvtoRobot SELL");
   }

   if(ok && (trade.ResultRetcode() == TRADE_RETCODE_DONE || trade.ResultRetcode() == TRADE_RETCODE_PLACED))
      Print(isBuy ? "BUY" : "SELL", " ochildi. Lot: ", lot, " SL: ", sl, " TP: ", tp);
   else
      Print("Bitim ochishda xato: ", trade.ResultRetcode(), " ", trade.ResultRetcodeDescription());
}

//+------------------------------------------------------------------+
//| Breakeven va trailing stop                                       |
//+------------------------------------------------------------------+
void ManagePositions(const double atr)
{
   if(atr <= 0 || (!InpUseBreakeven && !InpUseTrailing)) return;

   double stopsLevel = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(!IsMyPosition(ticket)) continue;

      double open = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl   = PositionGetDouble(POSITION_SL);
      double tp   = PositionGetDouble(POSITION_TP);
      ENUM_POSITION_TYPE type = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      double newSL = sl;

      if(type == POSITION_TYPE_BUY)
      {
         double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         if(InpUseBreakeven && bid - open >= InpBE_ATR * atr && (sl == 0.0 || sl < open))
            newSL = open;
         if(InpUseTrailing && bid - open >= InpTrail_ATR * atr)
         {
            double t = bid - InpTrail_ATR * atr;
            if(t > newSL) newSL = t;
         }
         newSL = NormalizeDouble(newSL, _Digits);
         if(newSL > sl + _Point && bid - newSL >= stopsLevel)
            if(!trade.PositionModify(ticket, newSL, tp))
               Print("SL o'zgartirishda xato #", ticket, ": ", trade.ResultRetcodeDescription());
      }
      else
      {
         double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         if(InpUseBreakeven && open - ask >= InpBE_ATR * atr && (sl == 0.0 || sl > open))
            newSL = open;
         if(InpUseTrailing && open - ask >= InpTrail_ATR * atr)
         {
            double t = ask + InpTrail_ATR * atr;
            if(newSL == 0.0 || t < newSL) newSL = t;
         }
         newSL = NormalizeDouble(newSL, _Digits);
         if(newSL > 0.0 && (sl == 0.0 || newSL < sl - _Point) && newSL - ask >= stopsLevel)
            if(!trade.PositionModify(ticket, newSL, tp))
               Print("SL o'zgartirishda xato #", ticket, ": ", trade.ResultRetcodeDescription());
      }
   }
}

//+------------------------------------------------------------------+
void ShowPanel(const double atr)
{
   string status = "ishlayapti";
   if(!TradingAllowed())       status = "Algo Trading O'CHIQ!";
   else if(DailyLossHit())     status = "kunlik zarar limiti - bugun yangi bitim yo'q";
   else if(!InTradingHours())  status = "savdo vaqti emas";
   else if(!SpreadOK())        status = "spred juda katta";

   Comment("AvtoSavdoRobot | ", _Symbol, " ", EnumToString(InpTF), "\n",
           "Holat: ", status, "\n",
           "BUY: ", CountPositions(POSITION_TYPE_BUY), "  SELL: ", CountPositions(POSITION_TYPE_SELL), "\n",
           "Oxirgi signal: ", lastSignal, "\n",
           "ATR: ", DoubleToString(atr, _Digits), "\n",
           "Balans: ", DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE), 2),
           "  Ekviti: ", DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2));
}

//+------------------------------------------------------------------+
void OnTick()
{
   UpdateDay();

   double atrBuf[];
   if(!GetBuffer(hATR, atrBuf)) return;
   double atr = atrBuf[1];

   // Har tikda: ochiq pozitsiyalarni boshqarish
   ManagePositions(atr);

   // Signallar faqat yangi sham ochilganda tekshiriladi
   datetime barTime = iTime(_Symbol, InpTF, 0);
   if(barTime == 0 || barTime == lastBarTime)
   {
      ShowPanel(atr);
      return;
   }

   double fast[], slow[], rsi[];
   if(!GetBuffer(hFast, fast) || !GetBuffer(hSlow, slow) || !GetBuffer(hRSI, rsi))
      return; // ma'lumot hali tayyor emas, keyingi tikda qayta urinadi
   lastBarTime = barTime;

   bool crossUp   = (fast[2] <= slow[2] && fast[1] > slow[1]);
   bool crossDown = (fast[2] >= slow[2] && fast[1] < slow[1]);

   bool buySignal  = crossUp   && rsi[1] > 50.0 && rsi[1] < InpRSIBuyMax;
   bool sellSignal = crossDown && rsi[1] < 50.0 && rsi[1] > InpRSISellMin;

   if(buySignal)  lastSignal = "BUY  " + TimeToString(barTime);
   if(sellSignal) lastSignal = "SELL " + TimeToString(barTime);

   if(!TradingAllowed()) { ShowPanel(atr); return; }

   // Teskari signalda yopish
   if(InpCloseOnOpposite)
   {
      if(buySignal)  ClosePositions(POSITION_TYPE_SELL);
      if(sellSignal) ClosePositions(POSITION_TYPE_BUY);
   }

   // Yangi bitim: bir vaqtda faqat bitta pozitsiya
   bool canOpen = !DailyLossHit() && InTradingHours() && SpreadOK();
   if(canOpen && CountPositions(POSITION_TYPE_BUY) + CountPositions(POSITION_TYPE_SELL) == 0)
   {
      if(buySignal)       OpenTrade(true,  atr);
      else if(sellSignal) OpenTrade(false, atr);
   }

   ShowPanel(atr);
}
//+------------------------------------------------------------------+
