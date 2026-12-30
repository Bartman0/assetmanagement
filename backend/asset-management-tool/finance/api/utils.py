from config_pannel.models import WaterScheme
from django.shortcuts import get_object_or_404
from datetime import timedelta


def get_water_scheme(slug):
	'''Return scheme objects is the object with given slug exists.'''
	return get_object_or_404(WaterScheme, slug = slug)


def get_prev_year_month(year,month):
	'''Return previous month of given month for A.D'''
	prev_month = month-1
	prev_year=year
	if prev_month == 0:
		prev_month = 12
		prev_year = year-1
	return {'prev_month':prev_month, 'prev_year':prev_year}

def str_to_datetime(date):
	'''Convert str date to datetime'''
	import datetime
	return datetime.datetime.strptime(date, "%Y-%m-%d").date()


def get_month_range_in_list(year_interval):
	'''Return the months of a year interval as [{'year': ..., 'month': ...}], Gregorian.'''
	date1 = year_interval.start_date
	date2 = year_interval.end_date
	months = []
	while date1 < date2:
		month = date1.month
		year  = date1.year
		months.append({'year':year,'month':month})
		next_month = month+1 if month != 12 else 1
		next_year = year + 1 if next_month == 1 else year
		date1 = date1.replace( month = next_month, year= next_year)

	if len(months) == 11:
		months.append({'year':date1.year,'month':date1.month})
	return months


def default_income_category(lang, data):
	'''Name of the default income category in the request's language (the <lang> URL segment).'''
	if lang == 'nep' and data == 'Water Sales':
		return 'पानी बिक्री'
	return data

def default_expense_category(lang, data):
	'''Name of the default expense category in the request's language (the <lang> URL segment).'''
	if lang == 'nep' and data == 'Maintenance':
		return 'मर्मतसम्भार'
	return data

def diff_month(d1, d2, d3):
	from datetime import datetime
	if d2 >= d1:
		return 12
	return (d1.year - d3.year) * 12 + d1.month - d3.month