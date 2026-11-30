// Benchmark-side DB access only. Python verifies container ownership before calling.
const path = require('node:path');
const { createRequire } = require('node:module');
const repo = path.resolve(__dirname, '../../..');
const load = createRequire(path.join(repo, 'QAirline/backend/package.json'));
const mongoose = load('mongoose');
const definitions = { airports: 'Airport', aircraft: 'Aircraft', users: 'User', passengers: 'Passenger', flights: 'Flight', bookings: 'Booking' };
async function main() {
  const uri = process.env.QAIRLINE_SEED_MONGO_URI || '';
  if (process.env.APITEST_ISOLATED_MONGO_VERIFIED !== 'true' || new URL(uri).hostname !== '127.0.0.1' || new URL(uri).port === '27017') throw new Error('Requires verified isolated MongoDB');
  await mongoose.connect(uri, { serverSelectionTimeoutMS: 10000 });
  try {
    const marker = await mongoose.connection.db.collection('__apitesting_environment').findOne({});
    if (marker?.id !== process.env.APITEST_ENVIRONMENT_ID) throw new Error('Environment marker mismatch');
    const models = Object.fromEntries(Object.entries(definitions).map(([name, model]) => [name, require(path.join(repo, `QAirline/backend/models/${model}Model`))]));
    const aliases = { users: { unlinked_user: 'f10000000000000000000001' }, airports: { unlinked_airport: 'f10000000000000000000002' }, aircraft: { unlinked_aircraft: 'f10000000000000000000003' }, flights: { one_seat_flight: 'f10000000000000000000004', full_destination_flight: 'f10000000000000000000005' } };
    if (process.env.APITEST_PREPARE_FIXTURES === 'true') {
      for (const [collection, entries] of Object.entries(aliases)) for (const [alias, id] of Object.entries(entries)) {
        if (await models[collection].exists({ _id: id })) continue;
        const original = await models[collection].findOne().lean();
        const copy = { ...original, _id: id };
        delete copy.__v;
        if (collection === 'users') Object.assign(copy, { username: alias, email: `${alias}@example.test`, bookings: [] });
        if (collection === 'airports') Object.assign(copy, { code: 'ZQA', name: alias, city: 'Fixture City' });
        if (collection === 'aircraft') copy.code = 'QA-UNLINKED';
        if (collection === 'flights') { copy.flightCode = alias; copy.flightClass = JSON.parse(JSON.stringify(original.flightClass)); copy.flightClass.economy.seatsAvailable = alias === 'one_seat_flight' ? 1 : 0; }
        await models[collection].insertMany([copy]);
      }
    }
    const collections = {};
    for (const [name, model] of Object.entries(models)) collections[name] = await model.find().select('-password -__v').sort({ _id: 1 }).lean();
    console.log(JSON.stringify({ collections, aliases }));
  } finally { await mongoose.disconnect(); }
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
