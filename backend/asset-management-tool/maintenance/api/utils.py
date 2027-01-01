import datetime
import calendar

# The Nepali responses write numbers, dates included, in Devanagari digits, and the
# Android app sends a log's date back as it got it when the log is edited.
DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')

def str_to_datetime(date):
    '''Return date by converting str date (YYYY-MM-DD, in Latin or Devanagari digits)'''
    return datetime.datetime.strptime(str(date).translate(DEVANAGARI_DIGITS), "%Y-%m-%d").date()

def add_months(date, months):
    '''Add month to date and retun new date.'''
    months_count = date.month + months

    # Calculate the year
    year = date.year + int(months_count / 12)

    # Calculate the month
    month = (months_count % 12)
    if month == 0:
        month = 12

    # Calculate the day
    day = date.day
    last_day_of_month = calendar.monthrange(year, month)[1]
    if day > last_day_of_month:
        day = last_day_of_month

    new_date = datetime.date(year, month, day)
    return new_date



from datetime import date
def add_year(startDate, num_year):
	# reconstruct date fully
	endDate = date(startDate.year + num_year, startDate.month, startDate.day)
	# replace year only
	endDate = startDate.replace(startDate.year + num_year)
	return endDate

def add_month_to_date(date, month):
    from dateutil.relativedelta import relativedelta
    return date + relativedelta(months=month)

def add_days_to_date(date, days):
    from datetime import datetime, timedelta

    date = datetime.strptime(str(date), "%Y-%m-%d")
    return (date + timedelta(days=days)).date()


from io import BytesIO
from PIL import Image
from django.core.files import File
def compress(image):
    try:
        im = Image.open(image)
        im = im.convert('RGB')
        im_io = BytesIO() 
        im.save(im_io, 'JPEG', quality=30) 
        new_image = File(im_io, name=image.name)
        return new_image
    except Exception as e:
        print(e, "-------------")
        return "error"


def days_maintanace_interval(apply_date):
    import calendar
    import datetime
    date = datetime.datetime.strptime(str(apply_date), "%Y-%m-%d")
    d = date.replace(month=12, day = calendar.monthrange(date.year, date.month)[1])
    delta = (d - date).days
    return delta+1

def month_maintanance_interval(apply_date):
    import datetime
    date = datetime.datetime.strptime(str(apply_date), "%Y-%m-%d")
    delta = 12-date.month
    return delta+1