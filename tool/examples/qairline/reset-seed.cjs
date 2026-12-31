// Called only after Python verifies the Docker container label and port mapping.
// With --serve it stays connected and resets once per input line, for experiments with many resets.
const path = require('node:path');
const crypto = require('node:crypto');
const { createRequire } = require('node:module');
const repo = path.resolve(__dirname, '../../..');
const load = createRequire(path.join(repo, 'QAirline/backend/package.json'));
const mongoose = load('mongoose');
const bcrypt = load('bcrypt');
const { buildSeedData, assertLocalMongoUri } = require(path.join(repo, 'QAirline/backend/seed/build-seed'));
const raw = require(path.join(repo, 'QAirline/seed/data.json'));
const definitions = { airports: 'Airport', aircraft: 'Aircraft', users: 'User', passengers: 'Passenger', flights: 'Flight', bookings: 'Booking' };

async function main() {
  const uri = process.env.QAIRLINE_SEED_MONGO_URI;
  assertLocalMongoUri(uri || '');
  if (!/^qairline-[a-f0-9]{12}$/.test(process.env.APITEST_ENVIRONMENT_ID || '') ||
      process.env.APITEST_ISOLATED_MONGO_VERIFIED !== 'true' || new URL(uri).port === '27017') {
    throw new Error('Reset requires a verified isolated environment on a non-default port');
  }
  const clock = new Date(process.env.APITEST_SEED_CLOCK);
  if (Number.isNaN(clock.getTime())) throw new Error('Explicit valid seed clock is required');
  const password = process.env.QAIRLINE_SEED_PASSWORD;
  if (!password || password.length < 8) throw new Error('Seed password is required');
  const seed = buildSeedData(raw, clock);
  const models = {};
  for (const [name, model] of Object.entries(definitions)) models[name] = require(path.join(repo, `QAirline/backend/models/${model}Model`));
  const hash = await bcrypt.hash(password, 10);
  const reset = async () => {
    const marker = await mongoose.connection.db.collection('__apitesting_environment').findOne({});
    if (marker && marker.id !== process.env.APITEST_ENVIRONMENT_ID) throw new Error('Environment marker mismatch');
    await mongoose.connection.db.dropDatabase();
    await mongoose.connection.db.collection('__apitesting_environment').insertOne({ id: process.env.APITEST_ENVIRONMENT_ID });
    for (const [name, model] of Object.entries(models)) {
      await model.createIndexes(); // Dropping the database also dropped the unique indexes.
      await model.insertMany(seed[name].map(record => name === 'users' ? { ...record, password: hash } : record));
    }
    const snapshot = {};
    for (const [name, model] of Object.entries(models)) {
      snapshot[name] = await model.find().select('-password -__v').sort({ _id: 1 }).lean();
    }
    const summary = {
      clock: clock.toISOString(),
      counts: Object.fromEntries(Object.entries(seed).map(([name, rows]) => [name, rows.length])),
      snapshot_digest: crypto.createHash('sha256').update(JSON.stringify(snapshot)).digest('hex'),
      fixtures: { user_id: seed.users[0]._id, flight_id: seed.flights[0]._id,
        passenger_ids: [seed.passengers[0]._id] }
    };
    console.log(JSON.stringify(summary));
  };
  await mongoose.connect(uri, { serverSelectionTimeoutMS: 15000 });
  try {
    if (!process.argv.includes('--serve')) return await reset();
    for await (const _ of require('node:readline').createInterface({ input: process.stdin })) await reset();
  } finally { await mongoose.disconnect(); }
}
main().catch(error => { console.error(error.message); process.exitCode = 1; });
