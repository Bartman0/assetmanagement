import datetime
from datetime import timedelta

def str_to_datetime(date):
	"""Convert str date to datetime"""
	
	return datetime.datetime.strptime(str(date), "%Y-%m-%d").date()

def apply_date_validation(apply_date,tool_start_date):
	'''Return True if apply date is grater than tool start date'''

	if apply_date > tool_start_date:
		return True
	return False


