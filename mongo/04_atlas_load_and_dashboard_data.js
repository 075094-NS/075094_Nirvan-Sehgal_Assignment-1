// =====================================================================
// 04_atlas_load_and_dashboard_data.js  -  075094 Nirvan Sehgal (DBMS)
// Loads the CLEAN data of Assignment 1 and Assignment 2 into MongoDB Atlas
// and builds small summary collections (dash_*) that the Atlas Charts
// dashboards read. Every summary uses the same pipeline as the
// assignment scripts, so dashboard numbers equal the report numbers.
// Run: paste into the mongosh tab of MongoDB Compass connected to Atlas.
// =====================================================================
var A1 = 'C:/Users/nirva/Documents/075094_Nirvan Sehgal_Assignment 1';   // edit if your folders are elsewhere
var A2 = 'C:/Users/nirva/Documents/075094_Nirvan Sehgal_Assignment 2';
var readJson = (p) => EJSON.parse(require('fs').readFileSync(p, 'utf8'));
var pct = (a, b) => ({ $round: [{ $multiply: [100, { $divide: [a, b] }] }, 2] });

// ----------------------------------------------------------- ASSIGNMENT 1
var lib = db.getSiblingDB('cityreads_library');
lib.dropDatabase();
['members', 'books', 'loans'].forEach(c => lib.getCollection(c).insertMany(readJson(`${A1}/data/clean/${c}.json`)));
lib.loans_rejected.insertMany(readJson(`${A1}/data/rejected/loans_rejected.json`));

// dashboard data
lib.dash_quality.insertMany([            // raw vs clean (outputs/reconciliation.txt)
  { collection: 'members', stage: '1 Raw', documents: 156 }, { collection: 'members', stage: '2 Clean', documents: 150 },
  { collection: 'books', stage: '1 Raw', documents: 203 },   { collection: 'books', stage: '2 Clean', documents: 200 },
  { collection: 'loans', stage: '1 Raw', documents: 1110 },  { collection: 'loans', stage: '2 Clean', documents: 1089 }]);
lib.loans.aggregate([{ $group: { _id: '$status', loans: { $sum: 1 } } },
  { $project: { _id: 0, status: '$_id', loans: 1 } }, { $out: 'dash_loans_by_status' }]);
lib.loans.aggregate([
  { $lookup: { from: 'members', localField: 'memberId', foreignField: '_id', as: 'm' } },
  { $group: { _id: { $first: '$m.memberType' }, loans: { $sum: 1 },
              lateReturns: { $sum: { $cond: [{ $gt: ['$fine', 0] }, 1, 0] } }, totalFineINR: { $sum: '$fine' } } },
  { $project: { _id: 0, memberType: '$_id', loans: 1, lateReturns: 1, totalFineINR: 1 } }, { $out: 'dash_fines_by_member_type' }]);
lib.loans.aggregate([
  { $lookup: { from: 'books', localField: 'bookId', foreignField: '_id', as: 'b' } },
  { $group: { _id: { $first: '$b.genre' }, loans: { $sum: 1 } } },
  { $project: { _id: 0, genre: '$_id', loans: 1 } }, { $out: 'dash_loans_by_genre' }]);
lib.loans.aggregate([
  { $group: { _id: { $dateToString: { format: '%Y-%m', date: '$issueDate' } }, loans: { $sum: 1 },
              lateReturns: { $sum: { $cond: [{ $gt: ['$fine', 0] }, 1, 0] } } } },
  { $project: { _id: 0, month: '$_id', loans: 1, lateReturns: 1 } }, { $out: 'dash_loans_by_month' }]);
lib.loans.aggregate([
  { $group: { _id: null, loans: { $sum: 1 }, overdue: { $sum: { $cond: [{ $eq: ['$status', 'overdue'] }, 1, 0] } },
              lateReturns: { $sum: { $cond: [{ $gt: ['$fine', 0] }, 1, 0] } }, totalFineINR: { $sum: '$fine' } } },
  { $project: { _id: 0, loans: 1, overdue: 1, lateReturns: 1, totalFineINR: 1,
                members: { $literal: 150 }, books: { $literal: 200 }, copies: { $literal: 406 }, rejectedLoans: { $literal: 11 } } },
  { $out: 'dash_kpis' }]);
print('A1 loaded:', JSON.stringify({ members: lib.members.countDocuments(), books: lib.books.countDocuments(),
  loans: lib.loans.countDocuments(), rejected: lib.loans_rejected.countDocuments() }));
printjson(lib.dash_kpis.findOne({}, { _id: 0 }));

// ----------------------------------------------------------- ASSIGNMENT 2
var ol = db.getSiblingDB('olist_a2');
ol.dropDatabase();
for (var i = 1; i <= 5; i++) { ol.orders.insertMany(readJson(`${A2}/data/clean/orders_${i}.json`), { ordered: false }); print('  orders part', i, 'loaded'); }
ol.products.insertMany(readJson(`${A2}/data/clean/products.json`), { ordered: false });
ol.sellers.insertMany(readJson(`${A2}/data/clean/sellers.json`), { ordered: false });
ol.orders.createIndex({ status: 1, purchasedAt: 1 });

var START = new Date('2017-01-01T00:00:00Z'), END = new Date('2018-09-01T00:00:00Z');
var population = { $match: { status: 'delivered', deliveredAt: { $ne: null }, purchasedAt: { $gte: START, $lt: END } } };
var lateness = { $addFields: { daysLate: { $dateDiff: { startDate: '$estimatedAt', endDate: '$deliveredAt', unit: 'day' } } } };
var isLate = { $gt: ['$daysLate', 0] };
var latestReview = { $addFields: { latest: { $arrayElemAt: [{ $filter: { input: '$reviews', as: 'r',
  cond: { $not: { $in: ['created_before_purchase', { $ifNull: ['$$r.qualityFlags', []] }] } } } }, -1] } } };

// Problem 1
ol.orders.aggregate([population, lateness,
  { $group: { _id: '$customer.state', orders: { $sum: 1 }, late: { $sum: { $cond: [isLate, 1, 0] } } } },
  { $project: { _id: 0, state: '$_id', orders: 1, late: 1, lateRatePct: pct('$late', '$orders'),
                rankedState: { $gte: ['$orders', 500] } } }, { $out: 'dash_late_by_state' }]);
ol.orders.aggregate([population, lateness,
  { $group: { _id: { $dateToString: { format: '%Y-%m', date: '$purchasedAt' } }, orders: { $sum: 1 },
              late: { $sum: { $cond: [isLate, 1, 0] } } } },
  { $project: { _id: 0, month: '$_id', orders: 1, late: 1, lateRatePct: pct('$late', '$orders') } }, { $out: 'dash_late_by_month' }]);
ol.orders.aggregate([population, lateness, latestReview, { $match: { latest: { $exists: true } } },
  { $group: { _id: { $cond: [isLate, 'Late', 'On time'] }, reviewedOrders: { $sum: 1 }, avgScore: { $avg: '$latest.score' },
              lowReviews: { $sum: { $cond: [{ $lte: ['$latest.score', 2] }, 1, 0] } } } },
  { $project: { _id: 0, delivery: '$_id', reviewedOrders: 1, avgScore: { $round: ['$avgScore', 2] },
                lowReviewPct: pct('$lowReviews', '$reviewedOrders') } }, { $out: 'dash_review_late_vs_ontime' }]);

// Problem 2
var base = [population,
  { $addFields: { sellerIds: { $setUnion: ['$items.sellerId', []] },
      latest: { $arrayElemAt: [{ $filter: { input: '$reviews', as: 'r',
        cond: { $not: { $in: ['created_before_purchase', { $ifNull: ['$$r.qualityFlags', []] }] } } } }, -1] },
      daysLate: { $dateDiff: { startDate: '$estimatedAt', endDate: '$deliveredAt', unit: 'day' } }, gmv: { $sum: '$items.price' } } },
  { $match: { sellerIds: { $size: 1 }, latest: { $exists: true } } },
  { $addFields: { sellerId: { $first: '$sellerIds' }, low: { $lte: ['$latest.score', 2] }, late: { $gt: ['$daysLate', 0] } } }];
var plat = ol.orders.aggregate([...base, { $group: { _id: null, orders: { $sum: 1 }, low: { $sum: { $cond: ['$low', 1, 0] } } } }]).toArray()[0];
var FLAG_PCT = Math.round(2 * 100 * plat.low / plat.orders * 100) / 100;
ol.orders.aggregate([...base,
  { $group: { _id: '$sellerId', orders: { $sum: 1 }, low: { $sum: { $cond: ['$low', 1, 0] } },
              late: { $sum: { $cond: ['$late', 1, 0] } }, gmv: { $sum: '$gmv' } } },
  { $match: { orders: { $gte: 50 } } },
  { $lookup: { from: 'sellers', localField: '_id', foreignField: '_id', as: 's' } },
  { $project: { _id: 0, sellerId: '$_id', sellerShort: { $substrCP: ['$_id', 0, 8] }, state: { $first: '$s.state' },
                orders: 1, lowReviews: '$low', lowRatePct: pct('$low', '$orders'), lateRatePct: pct('$late', '$orders'),
                gmvBRL: { $round: ['$gmv', 2] }, flagLinePct: { $literal: FLAG_PCT } } },
  { $addFields: { flagged: { $gte: ['$lowRatePct', FLAG_PCT] } } }, { $out: 'dash_seller_quality' }]);

print('A2 loaded:', JSON.stringify({ orders: ol.orders.countDocuments(), products: ol.products.countDocuments(),
  sellers: ol.sellers.countDocuments() }));
print('Check P1 (expect 96203 / 6531):', JSON.stringify(ol.dash_late_by_state.aggregate([{ $group: { _id: null,
  orders: { $sum: '$orders' }, late: { $sum: '$late' } } }]).toArray()[0]));
print('Check P2 (expect 408 eligible, 20 flagged, flag 24.67):', JSON.stringify({ eligible: ol.dash_seller_quality.countDocuments(),
  flagged: ol.dash_seller_quality.countDocuments({ flagged: true }), flagLine: FLAG_PCT }));
print('DONE');
