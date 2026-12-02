String formatMarketPrice(double price, String currency) {
  if (currency != 'KRW') return '\$${price.toStringAsFixed(2)}';
  final digits = price.round().toString();
  final buffer = StringBuffer();
  for (var index = 0; index < digits.length; index++) {
    if (index > 0 && (digits.length - index) % 3 == 0) buffer.write(',');
    buffer.write(digits[index]);
  }
  return '${buffer.toString()}원';
}
