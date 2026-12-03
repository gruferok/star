TradingLimits =
{
    max_attachments     = 3, -- ������������ ��������� ���������� ������ �������� � ������
    max_deals_per_day   = 0, -- ���������� ������ � ���� (0 - ��� �����������)
    expiration_time     = 900, -- ����� ����� ������
    maxAdverts          = 5, -- ������������ ���������� ����������
    advertDuration      = 48 * 60 * 60, -- ����� ����� ���������� (�������)
    minAccountRank      = 6, -- ����������� ������� �������
}

TradingTax =
{
    { tax = 0  , moneyMax =   500, },
    { tax = 0.1, moneyMax =  2000, },
    { tax = 0.2, moneyMax =  4000, },
    { tax = 0.3, moneyMax = 10000, },
    { tax = 0.5, moneyMax =     0, }, -- moneyMax = �������������
}
