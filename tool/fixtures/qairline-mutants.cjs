// Explicit test-only preload. Normal QAirline never loads this file.
const path = require('node:path');
const repo = path.resolve(__dirname, '../..');
const id = process.env.APITEST_MUTANT_ID;
if (!['booking-price', 'cancel-seats', 'passenger-shape'].includes(id) ||
    process.env.APITEST_ISOLATED_MONGO_VERIFIED !== 'true' ||
    !/^qairline-[a-f0-9]{12}$/.test(process.env.APITEST_ENVIRONMENT_ID || '') ||
    process.env.QAIRLINE_SCHEDULER_ENABLED !== 'false' || new URL(process.env.MONGO_URI).port === '27017') {
  throw new Error('Mutants require an explicitly owned isolated test environment');
}
const load = name => require(path.join(repo, 'QAirline/backend', name));
if (id === 'booking-price') {
  const controller = load('controllers/BookingController');
  const Booking = load('models/BookingModel');
  const original = controller.createBooking;
  controller.createBooking = async (req, res) => {
    const json = res.json.bind(res);
    res.json = async body => {
      if (res.statusCode === 201 && body.booking) {
        body.booking.totalPrice += 100;
        await Booking.updateOne({ _id: body.booking._id }, { $set: { totalPrice: body.booking.totalPrice } });
      }
      return json(body);
    };
    return original(req, res);
  };
} else if (id === 'cancel-seats') {
  const controller = load('controllers/BookingController');
  const Booking = load('models/BookingModel');
  const Flight = load('models/FlightModel');
  const original = controller.deleteBooking;
  controller.deleteBooking = async (req, res) => {
    // A malformed ID must fail exactly as it does without the mutant.
    const booking = await Booking.findById(req.params.id).lean().catch(() => null);
    const json = res.json.bind(res);
    res.json = async body => {
      if (res.statusCode === 200 && booking) {
        await Flight.updateOne({ _id: booking.flightID }, { $inc: { [`flightClass.${booking.flightClass}.seatsAvailable`]: -booking.passengerCount } });
      }
      return json(body);
    };
    return original(req, res);
  };
} else {
  const controller = load('controllers/PassengerController');
  const original = controller.getAllPassengers;
  controller.getAllPassengers = async (req, res) => {
    const json = res.json.bind(res);
    res.json = body => json(res.statusCode === 200 && Array.isArray(body) ? { passengers: body } : body);
    return original(req, res);
  };
}
