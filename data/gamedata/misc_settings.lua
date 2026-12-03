
-- ���������� AOE ����������� � ����������� �� "��������" �������
BlastWaveSignatureCoef = 
{
	[ ai.Signature.TINY ]		= 0.15,
	[ ai.Signature.SMALL ]		= 0.66, -- ����� �����/���������
	[ ai.Signature.MEDIUM ] 	= 1, -- ����������
	[ ai.Signature.LARGE ]		= 1.25, -- ������� � ���������
	[ ai.Signature.HUGE ]		= 1.75, -- ���������
}

-- ���������� ����������� � ����������� �� "��������" ������� ��� "���������" ��������
ExplosionShootSignatureCoef = 
{
	[ ai.Signature.TINY ]		= 1,
	[ ai.Signature.SMALL ]		= 1, -- ����� �����/���������
	[ ai.Signature.MEDIUM ] 	= 1, -- ����������
	[ ai.Signature.LARGE ]		= 1, -- ������� � ���������
	[ ai.Signature.HUGE ]		= 2.0, -- ���������
}

-- ��������������� ��������� � ����������� �� ��������� ����
--#36268
RemoteHealSignatureCoef = 
{
    [ ai.Signature.TINY ]		= 0.25,
    [ ai.Signature.SMALL ]		= 0.5,
    [ ai.Signature.MEDIUM ] 	= 0.75,
    [ ai.Signature.LARGE ]		= 1,
    [ ai.Signature.HUGE ]		= 1.25,
}

-- ��������������� ������ � ����������� �� ��������� ����
--#0060413
RewardSignatureCoef = 
{
    [ ai.Signature.TINY ]		= 1,
    [ ai.Signature.SMALL ]		= 1,
    [ ai.Signature.MEDIUM ] 	= 1,
    [ ai.Signature.LARGE ]		= 1, --1.2,
    [ ai.Signature.HUGE ]		= 1, --2,
}

-- ���������� ������������� ��������� �������
-- #0055549
PassiveModuleDiminishing = 
{
	1.0,	-- 1 ������ = 1 * 100% = 100%
	0.9,	-- 2 ������ =  180%
	0.8,	-- 3 ������ =  240%
}
