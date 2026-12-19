from main_modules import module_api_accounts


def load_account_details(exchange_id, account_name=None):
    if not account_name:
        return {}
    exchange_name = str(exchange_id or "").strip().lower()
    managed_details = module_api_accounts.load_managed_account_details(exchange_name, account_name)
    if managed_details:
        return managed_details
    return {}
