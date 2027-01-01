export function simulateRule({ load, tier, month, price, start, stop, battery, demandRate, ceiling }) {
  const step = battery.powerKw / 4
  const grid = []
  const stored = []
  const months = []
  let energy = battery.capacityKwh / 2
  for (let t = start; t < stop; t += 1) {
    if (!months.length || months.at(-1).month !== month[t]) months.push({ month: month[t], energy: 0, demand: 0, wear: 0, peak: 0 })
    const bill = months.at(-1)
    const limit = Math.max(bill.peak, ceiling)
    const request = [step, 0, -step][tier[t]]
    const wanted = Math.max(Math.min(request, limit / 4 - load[t]), -step)
    const charge = Math.min(Math.max(wanted, 0), (battery.capacityKwh - energy) / battery.efficiency)
    const discharge = Math.min(Math.max(-wanted, 0), energy * battery.efficiency, load[t])
    energy += charge * battery.efficiency - discharge / battery.efficiency
    const drawn = load[t] + charge - discharge
    bill.energy += drawn * price[t]
    bill.wear += (charge + discharge) * battery.wearPerKwh
    bill.peak = Math.max(bill.peak, drawn * 4)
    bill.demand = bill.peak * demandRate
    grid.push(drawn)
    stored.push(energy)
  }
  return { grid, stored, months, bill: months.reduce((sum, item) => sum + item.energy + item.demand + item.wear, 0) }
}
