// Pilot-only faults, fixed before any proposal was opened. No-op outside the isolated server process.
const path = require('node:path');
const id = process.env.PILOT_FAULT;
if (id && (process.argv[1] || '').endsWith('server.js')) {
  if (process.env.APITEST_ISOLATED_MONGO_VERIFIED !== 'true' || new URL(process.env.MONGO_URI).port === '27017')
    throw new Error('isolated environment required');
  const load = n => require(path.join(process.cwd(), n));
  const after = (ctrl, name, hook) => {
    const original = ctrl[name];
    ctrl[name] = async (req, res) => {
      const json = res.json.bind(res);
      res.json = async body => json(await hook(req, res, body) || body);
      return original(req, res);
    };
  };
  const B = load('controllers/BookingController'), F = load('controllers/FlightController');
  const A = load('controllers/AircraftController'), P = load('controllers/AirportController');
  const Booking = load('models/BookingModel'), Flight = load('models/FlightModel'), User = load('models/UserModel');
  const Aircraft = load('models/AircraftModel');
  const faults = {
    'price-ignores-count': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) { b.booking.totalPrice /= b.booking.passengerCount;
        await Booking.updateOne({ _id: b.booking._id }, { $set: { totalPrice: b.booking.totalPrice } }); } }),
    'no-seat-hold': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) await Flight.updateOne({ _id: b.booking.flightID },
        { $inc: { [`flightClass.${b.booking.flightClass}.seatsAvailable`]: b.booking.passengerCount } }); }),
    'accept-count-mismatch': () => { const o = B.createBooking; B.createBooking = (q, r) => {
      if (Array.isArray(q.body.passengerIDs) && q.body.passengerIDs.length) q.body.passengerCount = q.body.passengerIDs.length;
      return o(q, r); }; },
    'accept-bad-times': () => { const o = F.createFlight; F.createFlight = (q, r) => {
      const d = new Date(q.body.departureTime), a = new Date(q.body.arrivalTime);
      if (a <= d) q.body.arrivalTime = new Date(+d + 3600000).toISOString(); return o(q, r); }; },
    'delete-airport-noop': () => { const Airport = load('models/AirportModel'); P.deleteAirport = async (q, r) => {
      const airport = await Airport.findById(q.params.id);
      return airport ? r.status(200).json({ message: 'Airport deleted successfully', airport })
        : r.status(404).json({ message: 'Airport not found' }); }; },
    'update-aircraft-lost': () => { A.updateAircraft = async (q, r) => {
      const doc = await Aircraft.findById(q.params.id).lean();
      return doc ? r.status(200).json({ message: 'Aircraft updated successfully', aircraft: { ...doc, ...q.body } })
        : r.status(404).json({ message: 'Aircraft not found' }); }; },
    'update-booking-stale-price': () => { const o = B.updateBooking; B.updateBooking = async (q, r) => {
      const before = await Booking.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before) { b.booking.totalPrice = before.totalPrice;
        await Booking.updateOne({ _id: before._id }, { $set: { totalPrice: before.totalPrice } }); } return json(b); };
      return o(q, r); }; },
    'user-link-missing': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) await User.updateOne({ _id: b.booking.userID }, { $pull: { bookings: b.booking._id } }); }),
    'search-wrong-destination': () => after(F, 'searchFlights', async (q, r, b) => {
      if (r.statusCode === 200 && Array.isArray(b) && b.length) { const x = JSON.parse(JSON.stringify(b));
        x[x.length - 1].arrivalAirportDetails.city = 'Elsewhere'; return x; } }),
  };
  if (!faults[id]) throw new Error('unknown pilot fault'); faults[id]();
}
