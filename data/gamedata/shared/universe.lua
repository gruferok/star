--
UniverseSettings = 
{
	-- ����� ������������ ���, ������
	conflictDurationTime = 50,	-- #67206 ������������ ��������� ������ � �4 � �5 �� 20 � 35 ����� �������������

	--#92657 ������ ������
	civilianZoneCost = 1000, -- ����, ������� ����� 1000
	civilianZoneDuration = 3600*12, -- ������������, ������� 3600*12

	-- ���� ����������� ���������, ������� (+5 ��� ������-��)
	move_coef_far			= 95,	--40 #110670
	move_coef_close			= 45,	--20

	--
	NewYearStages =
	{
		-- stage -> day
		[1] = 0,
		[2] = 7,
		[3] = 11,
		[4] = 13,
		[5] = 17,
		[6] = 22,
		[7] = 27, -- last stage indicate that event is end
	}
}
