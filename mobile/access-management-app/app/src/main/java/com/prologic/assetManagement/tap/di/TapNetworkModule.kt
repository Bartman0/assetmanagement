package com.prologic.assetManagement.tap.di

import com.prologic.assetManagement.tap.data.ITapRepository
import com.prologic.assetManagement.tap.data.TapRepository
import com.prologic.assetManagement.tap.data.remote.TapService
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import retrofit2.Retrofit
import javax.inject.Singleton

@InstallIn(SingletonComponent::class)
@Module
object TapNetworkModule {
    @Provides
    @Singleton
    fun provideTapService(retrofit: Retrofit): TapService = retrofit.create(TapService::class.java)

    @Provides
    fun provideTapRepository(repository: TapRepository): ITapRepository = repository
}
